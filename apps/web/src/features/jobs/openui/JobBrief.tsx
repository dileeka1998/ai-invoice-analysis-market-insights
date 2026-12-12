import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { createLibrary, defineComponent, Renderer } from '@openuidev/react-lang';
import { z } from 'zod/v4';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
import { formatFileSize, nextStep, statusLabels } from '../utils/job-status';

const Context = createContext<UploadJob | null>(null);

function useJob() {
  const job = useContext(Context);
  if (!job) throw new Error('An upload job is required to render its brief.');
  return job;
}

function State() {
  const { status } = useJob();
  return <div><h3>Status</h3><p>{statusLabels[status]}</p></div>;
}

function FileDetails() {
  const { filename, byteLength } = useJob();
  return <div><h3>File</h3><p>{filename} · {formatFileSize(byteLength)}</p></div>;
}

function Next() {
  const job = useJob();
  return <div><h3>Next step</h3><p>{nextStep(job)}</p></div>;
}

const JobState = defineComponent({ name: 'JobState', description: 'Displays the recorded status.',
  props: z.object({}), component: State });
const JobFile = defineComponent({ name: 'JobFile', description: 'Displays the file name and size.',
  props: z.object({}), component: FileDetails });
const JobNext = defineComponent({ name: 'JobNext', description: 'Explains the next step.',
  props: z.object({}), component: Next });
const Brief = defineComponent({
  name: 'JobBrief', description: 'Groups the read-only upload facts.',
  props: z.object({ items: z.array(z.union([JobState.ref, JobFile.ref, JobNext.ref])) }),
  component: ({ props, renderNode }) => <div className="job-brief-content">{renderNode(props.items)}</div>,
});

const library = createLibrary({ root: 'JobBrief', components: [Brief, JobState, JobFile, JobNext] });

export default function JobBrief({ job, brief }: { job: UploadJob; brief: JobBriefResponse }) {
  const [invalid, setInvalid] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    heading.current?.focus();
  }, []);

  return <Context.Provider value={job}>
    <section className="job-brief" aria-label="Upload brief">
      <h2 ref={heading} tabIndex={-1}>Upload brief</h2>
      <p className="muted">{invalid ? 'Standard layout' : brief.source === 'model' ? 'Model-generated layout' : 'Local layout'}</p>
      {invalid ? <div className="job-brief-content"><State /><FileDetails /><Next /></div>
        : <Renderer response={brief.response} library={library} onError={errors => {
          if (errors.length > 0) setInvalid(true);
        }} />}
    </section>
  </Context.Provider>;
}
