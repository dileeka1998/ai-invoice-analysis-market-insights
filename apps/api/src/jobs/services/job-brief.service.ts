import { Injectable } from '@nestjs/common';
import { PublicJob } from '../mappers/job.mapper';

const overview = 'root = JobBrief([JobState(), JobFile(), JobNext()])';
const nextStep = 'root = JobBrief([JobState(), JobNext(), JobFile()])';
const layouts = [overview, nextStep];

function configuredProvider() {
  const base = process.env.OPENUI_API_BASE_URL;
  const model = process.env.OPENUI_MODEL;
  if (!base && !model) return null;
  if (!base || !model) throw new Error('Set both OPENUI_API_BASE_URL and OPENUI_MODEL.');
  const url = new URL(base);
  const local = url.protocol === 'http:' && ['localhost', '127.0.0.1', 'host.docker.internal'].includes(url.hostname);
  if ((!local && url.protocol !== 'https:') || url.username || url.password || url.search || url.hash) {
    throw new Error('OPENUI_API_BASE_URL must use HTTPS or a supported local HTTP host.');
  }
  url.pathname = `${url.pathname.replace(/\/$/, '')}/chat/completions`;
  return { url, model, apiKey: process.env.OPENUI_API_KEY };
}

@Injectable()
export class JobBriefService {
  private readonly provider = configuredProvider();

  async compose(job: PublicJob): Promise<{ response: string; source: 'local' | 'model' }> {
    const fallback = { response: job.status === 'queued' ? nextStep : overview, source: 'local' as const };
    if (!this.provider) return fallback;
    const { url, model, apiKey } = this.provider;
    try {
      const result = await fetch(url, {
        method: 'POST',
        redirect: 'error',
        headers: { 'Content-Type': 'application/json', ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : {}) },
        signal: AbortSignal.timeout(6000),
        body: JSON.stringify({
          model,
          messages: [
            { role: 'system', content: `Compose a read-only job brief in OpenUI Lang. Return exactly one of these
expressions without Markdown. Put JobNext ahead of JobFile when next steps are important.
${layouts.join('\n')}` },
            { role: 'user', content: `Job status: ${job.status}` },
          ],
        }),
      });
      if (!result.ok) return fallback;
      const body = await result.json() as { choices?: { message?: { content?: unknown } }[] };
      const generated = body.choices?.[0]?.message?.content;
      if (typeof generated !== 'string' || generated.length > 250) return fallback;
      const selected = layouts.find(layout => layout.replace(/\s/g, '') === generated.replace(/\s/g, ''));
      return selected ? { response: selected, source: 'model' } : fallback;
    } catch {
      return fallback;
    }
  }
}
