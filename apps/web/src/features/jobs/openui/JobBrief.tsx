import { createContext, useContext, useState } from 'react';
import { createLibrary, defineComponent, Renderer } from '@openuidev/react-lang';
import { z } from 'zod/v4';
import type { JobBriefResponse } from '../api/jobs';
import type { UploadBriefContext } from '../components/UploadBriefFacts';
import { StandardBrief, UploadBriefFact } from '../components/UploadBriefFacts';

const Context = createContext<UploadBriefContext | null>(null);

function useJob() {
  const job = useContext(Context);
  if (!job) throw new Error('An upload job is required to render its brief.');
  return job;
}

function State() {
  return <UploadBriefFact name="Status" {...useJob()} />;
}

function FileDetails() {
  return <UploadBriefFact name="File" {...useJob()} />;
}

function Next() {
  return <UploadBriefFact name="Next step" {...useJob()} />;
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

export default function JobBrief({ brief, ...context }: UploadBriefContext & { brief: JobBriefResponse }) {
  const [invalid, setInvalid] = useState(false);
  if (invalid) return <StandardBrief {...context} />;

  return <Context.Provider value={context}>
    <Renderer response={brief.response} library={library} onError={errors => {
      if (errors.length > 0) setInvalid(true);
    }} />
    <small className="layout-origin">{brief.source === 'model' ? 'Model-generated layout' : 'Local layout'}</small>
  </Context.Provider>;
}
