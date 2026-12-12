import { createContext, useContext, useState } from 'react';
import { createLibrary, defineComponent, Renderer } from '@openuidev/react-lang';
import { z } from 'zod/v4';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
import { StandardBrief, UploadBriefFact } from '../components/UploadBriefFacts';

const Context = createContext<UploadJob | null>(null);

function useJob() {
  const job = useContext(Context);
  if (!job) throw new Error('An upload job is required to render its brief.');
  return job;
}

function State() {
  return <UploadBriefFact name="Status" job={useJob()} />;
}

function FileDetails() {
  return <UploadBriefFact name="File" job={useJob()} />;
}

function Next() {
  return <UploadBriefFact name="Next step" job={useJob()} />;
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
  if (invalid) return <StandardBrief job={job} />;

  return <Context.Provider value={job}>
    <p className="muted">{brief.source === 'model' ? 'Model-generated layout' : 'Local layout'}</p>
    <Renderer response={brief.response} library={library} onError={errors => {
      if (errors.length > 0) setInvalid(true);
    }} />
  </Context.Provider>;
}
