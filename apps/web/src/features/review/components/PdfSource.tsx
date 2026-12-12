import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist';
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

GlobalWorkerOptions.workerSrc = workerUrl;

function PdfPage({ document, page, children }: { document: PDFDocumentProxy; page: number; children: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    let disposed = false;
    let render: RenderTask | undefined;
    async function draw() {
      const pdfPage = await document.getPage(page);
      if (disposed || !canvas.current) return;
      const element = canvas.current;
      const base = pdfPage.getViewport({ scale: 1 });
      const viewport = pdfPage.getViewport({ scale: 1800 / Math.max(base.width, base.height) });
      element.width = Math.ceil(viewport.width);
      element.height = Math.ceil(viewport.height);
      render = pdfPage.render({ canvas: element, viewport });
      await render.promise;
      if (!disposed) setReady(true);
    }
    draw().catch(() => {
      if (!disposed) setError(true);
    });
    return () => {
      disposed = true;
      render?.cancel();
    };
  }, [document, page]);

  return <>
    {error && <p role="alert">This PDF page could not be displayed.</p>}
    {!ready && !error && <p role="status">Rendering page…</p>}
    <div className="review-page" hidden={!ready}>
      <canvas ref={canvas} role="img" aria-label={`Original PDF page ${page}`} />
      {ready && children}
    </div>
  </>;
}

export default function PdfSource({ file, page, children }: { file: Blob; page: number; children: ReactNode }) {
  const [document, setDocument] = useState<PDFDocumentProxy>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let disposed = false;
    let loading: ReturnType<typeof getDocument> | undefined;
    async function open() {
      const bytes = await file.arrayBuffer();
      if (disposed) return;
      loading = getDocument({ data: bytes, enableXfa: false, maxImageSize: 25_000_000, useWorkerFetch: false });
      const pdf = await loading.promise;
      if (!disposed) setDocument(pdf);
    }
    open().catch(() => {
      if (!disposed) setFailed(true);
    });
    return () => {
      disposed = true;
      loading?.destroy().catch(() => undefined);
    };
  }, [file]);

  if (failed) return <p role="alert">The original PDF could not be opened.</p>;
  if (!document) return <p role="status">Opening PDF…</p>;
  return <PdfPage key={page} document={document} page={page}>{children}</PdfPage>;
}
