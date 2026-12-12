"""Run the EVAL-02 CPU workers and retain their original terminal predictions."""
import argparse
import json
import os
from pathlib import Path
import platform
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
from time import perf_counter
from uuid import uuid4

from contracts.validate import validate_extraction
from research.data.audit_docile_splits import read_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION, fitting_pilot_ids
from research.evaluation.eval02_worker import empty_predictions, extraction, issue
from research.evaluation.freeze_experiment import ENVIRONMENTS, FINAL_SPLITS, OUTPUT, source_hash, verify
from research.model.train_invoice_model import sha256_file

RUN_ROOT = ROOT / '.local-runs' / 'eval02'
METHODS = ('rules', 'layoutlmv3')
HARNESS = ('eval02_worker.py', 'run_eval02.py', 'score_eval02.py')


def harness_hashes():
    return {name: source_hash(Path(__file__).with_name(name)) for name in HARNESS}


def workload(manifest, smoke):
    if smoke:
        ids = fitting_pilot_ids(PREPARATION)
        return {'fitting_smoke': ids[len(manifest['warmup_order']):][:2]}
    return {
        name: sorted(read_ids((ROOT / manifest['workload'][name]['file']).read_bytes(), name))
        for name in FINAL_SPLITS
    }


def schedule(ids, budget):
    for split in ids:
        count = budget['primary_repetitions'] if split == next(iter(FINAL_SPLITS)) else 1
        for repetition in range(1, count + 1):
            for method in METHODS:
                yield split, repetition, method


class WorkerFailure(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Worker:
    def __init__(self, method, plan, directory, sequence):
        import psutil

        self.psutil = psutil
        self.peak = 0
        self.budget = plan['resource_budget']
        self.queue = Queue()
        self.log = (directory / f'worker-{sequence}.stderr.log').open('w', encoding='utf-8')
        environment = dict(os.environ, PYTHONUTF8='1', TOKENIZERS_PARALLELISM='false')
        for option in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
            environment[option] = str(self.budget['threads'])
        self.started = perf_counter()
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-m', 'research.evaluation.eval02_worker',
                 method, str(directory.parents[2] / 'plan.json')],
                cwd=ROOT, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=self.log, encoding='utf-8', bufsize=1,
            )
        except OSError:
            self.log.close()
            raise
        self.monitor = psutil.Process(self.process.pid)
        self.reader = Thread(target=self.read_replies, daemon=True)
        self.reader.start()

    def read_replies(self):
        for line in self.process.stdout:
            self.queue.put(line)
        self.queue.put(None)

    def check_resources(self):
        tree_peak = 0
        try:
            processes = [self.monitor, *self.monitor.children(recursive=True)]
        except self.psutil.NoSuchProcess:
            processes = []
        for process in processes:
            try:
                tree_peak += process.memory_info().peak_wset
            except self.psutil.NoSuchProcess:
                continue
        self.peak = max(self.peak, tree_peak)
        if self.peak > self.budget['working_set_bytes']:
            raise WorkerFailure('WORKING_SET_LIMIT')

    def receive(self, deadline, timeout_code):
        while True:
            self.check_resources()
            lower_bound = deadline - perf_counter()
            if lower_bound <= 0:
                raise WorkerFailure(timeout_code)
            try:
                line = self.queue.get(timeout=min(lower_bound, 0.05))
            except Empty:
                continue
            self.check_resources()
            if line is None:
                raise WorkerFailure('WORKER_EXITED')
            return json.loads(line)

    def ready(self):
        reply = self.receive(self.started + self.budget['startup_seconds'], 'STARTUP_TIMEOUT')
        if reply != {'ready': True}:
            raise RuntimeError('Expected a startup message from the worker.')
        return perf_counter() - self.started

    def attempt(self, docid, run_id):
        started = perf_counter()
        try:
            self.process.stdin.write(json.dumps({'docid': docid, 'run_id': run_id}) + '\n')
            self.process.stdin.flush()
        except (BrokenPipeError, OSError) as error:
            raise WorkerFailure('WORKER_EXITED') from error
        extracted = self.receive(started + self.budget['document_seconds'], 'DOCUMENT_TIMEOUT')
        if extracted['extraction_seconds'] > self.budget['document_seconds']:
            raise WorkerFailure('DOCUMENT_TIMEOUT')
        return self.receive(perf_counter() + self.budget['document_seconds'], 'RESULT_TIMEOUT')

    def close(self):
        if self.process.poll() is None:
            # Windows virtual environments launch the interpreter as a child process.
            try:
                for child in self.monitor.children(recursive=True):
                    try:
                        child.kill()
                    except self.psutil.NoSuchProcess:
                        pass
            except self.psutil.NoSuchProcess:
                pass
            self.process.kill()
        self.process.wait()
        self.reader.join()
        self.process.stdin.close()
        self.process.stdout.close()
        self.log.close()


def evaluate_worker(plan, split, repetition, method, directory):
    directory.mkdir(parents=True)
    ids = plan['ids'][split]
    worker, sequence = None, 0
    attempts = []
    with (directory / 'runtime.jsonl').open('w', encoding='utf-8') as log:
        def event(payload):
            print(json.dumps(payload), file=log, flush=True)

        try:
            for index, docid in enumerate(ids, start=1):
                if worker is None:
                    sequence += 1
                    worker = Worker(method, plan, directory, sequence)
                    try:
                        startup_seconds = worker.ready()
                        event({'worker': sequence, 'event': 'startup', 'seconds': startup_seconds})
                        for warm_index, warm_id in enumerate(plan['warmup_order']):
                            reply = worker.attempt(warm_id, f'warmup-{warm_index}')
                            if json.loads(reply['record_json'])['processing']['status'] != 'completed':
                                raise WorkerFailure('WARMUP_EXTRACTION_FAILED')
                            event({'worker': sequence, 'event': 'warmup', 'document_id': warm_id,
                                   'seconds': reply['extraction_seconds']})
                    except WorkerFailure as error:
                        event({'worker': sequence, 'event': 'initialization_failed', 'code': error.code,
                               'wall_seconds': perf_counter() - worker.started,
                               'peak_working_set_bytes': worker.peak})
                        raise
                run_id = f"{plan['run_id']}-{split}-{repetition}-{method}-{index}"
                started = perf_counter()
                failure = None
                try:
                    reply = worker.attempt(docid, run_id)
                except WorkerFailure as error:
                    peak = worker.peak
                    worker.close()
                    worker = None
                    failure = error.code
                    record = validate_extraction(extraction(
                        docid, run_id, method, plan['methods'][method], empty_predictions(),
                        [issue(failure, 'The inference worker could not finish this attempt.')],
                    ))
                    reply = {'record_json': json.dumps(record), 'extraction_seconds': None,
                             'validation_serialization_seconds': None}
                else:
                    record = json.loads(reply['record_json'])
                    peak = worker.peak
                path = directory / 'extractions' / f'{docid}.json'
                path.parent.mkdir(exist_ok=True)
                path.write_text(reply['record_json'] + '\n', encoding='utf-8')
                attempt = {
                    'event': 'attempt', 'worker': sequence, 'document_id': docid,
                    'status': record['processing']['status'],
                    'error_codes': sorted({error['code'] for error in record['processing']['errors']}),
                    'worker_failure': failure, 'wall_seconds': perf_counter() - started,
                    'extraction_seconds': reply['extraction_seconds'],
                    'validation_serialization_seconds': reply['validation_serialization_seconds'],
                    'peak_working_set_bytes': peak, 'sha256': sha256_file(path),
                }
                attempts.append(attempt)
                event(attempt)
                if index % 25 == 0 or index == len(ids):
                    print(f'{split} repetition {repetition} {method} {index}/{len(ids)}', flush=True)
        finally:
            if worker is not None:
                worker.close()
    write_json(directory / 'attempts.json', attempts)


def run(smoke):
    import psutil

    manifest = verify()
    expected_platform = manifest['preflight']['model']['platform']
    if sys.platform != 'win32' or platform.platform() != expected_platform:
        raise ValueError('Run on the Windows platform recorded at EVAL-01.')
    expected_python = ROOT / ENVIRONMENTS['inference'] / 'Scripts' / 'python.exe'
    if Path(sys.executable).resolve() != expected_python.resolve():
        raise ValueError('Run inference with the frozen DATA-02 environment.')
    run_id = f'smoke-{uuid4().hex}' if smoke else 'reserved-v1'
    directory = RUN_ROOT / run_id
    directory.mkdir(parents=True)
    plan = {
        'run_id': run_id, 'mode': 'smoke' if smoke else 'reserved',
        'freeze_sha256': sha256_file(OUTPUT / 'manifest.json'),
        'harness_sources': harness_hashes(), 'platform': platform.platform(),
        'processor': platform.processor(), 'logical_cpus': psutil.cpu_count(),
        'ids': workload(manifest, smoke), 'warmup_order': manifest['warmup_order'],
        'resource_budget': manifest['resource_budget'], 'methods': manifest['methods'],
    }
    write_json(directory / 'plan.json', plan)
    print(f'Private artifacts: {directory.relative_to(ROOT)}', flush=True)
    for split, repetition, method in schedule(plan['ids'], plan['resource_budget']):
        evaluate_worker(plan, split, repetition, method, directory / split / str(repetition) / method)
    write_json(directory / 'inference-completed.json', {'plan_sha256': sha256_file(directory / 'plan.json')})
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('smoke', 'reserved'))
    args = parser.parse_args()
    try:
        run(args.mode == 'smoke')
    except FileExistsError:
        parser.exit(1, 'The evaluation directory already exists. See the run guide for recovery.\n')


if __name__ == '__main__':
    main()
