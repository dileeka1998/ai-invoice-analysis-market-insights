import { useState } from 'react';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { defaultLayout, movePanel, panelNames, togglePanel } from './layout';
import type { Layout } from './layout';
import './canvas.css';

export interface CanvasSettings {
  layout: Layout;
  onLayout: (layout: Layout) => void;
}

export function CanvasControls({ layout, onLayout }: CanvasSettings) {
  const [editing, setEditing] = useState(false);
  const hidden = defaultLayout.filter(panel => !layout.includes(panel));
  const count = layout.length;
  return <section className="canvas-controls" aria-label="Canvas layout">
    <div className="canvas-toolbar">
      <h2><DetailIcon name="brief" />Report canvas <span className="field-count">{count} of {defaultLayout.length}</span></h2>
      <button type="button" className="secondary" aria-expanded={editing} aria-controls="canvas-editor"
        onClick={() => setEditing(!editing)}>
        <DetailIcon name={editing ? 'check' : 'edit'} />{editing ? 'Done' : 'Customize'}
      </button>
    </div>
    <div className="workspace-panel canvas-editor" id="canvas-editor" hidden={!editing}>
      <div className="canvas-toolbar">
        <p>Choose at least one report. Use the arrows to change the order.</p>
        <button type="button" className="canvas-reset" onClick={() => onLayout(defaultLayout)}>Reset layout</button>
      </div>
      <div className="canvas-choices">
        {[...layout, ...hidden].map((panel, index) => {
          const name = panelNames[panel];
          const shown = index < count;
          return <div className="canvas-choice" key={panel} data-shown={shown}>
            <label>
              <input type="checkbox" checked={shown} disabled={shown && count === 1}
                onChange={() => onLayout(togglePanel(layout, panel))} />
              {name}
            </label>
            {shown && <div className="canvas-position">
              <span aria-hidden="true">{index + 1}</span>
              {([-1, 1] as const).map(step => {
                const text = 'Move ' + name + (step < 0 ? ' earlier' : ' later');
                return <button type="button" key={step} title={text} aria-label={text}
                  aria-disabled={index + step < 0 || index + step >= count}
                  onClick={() => onLayout(movePanel(layout, panel, step))}>
                  <DetailIcon name={step < 0 ? 'back' : 'arrow'} />
                </button>;
              })}
            </div>}
          </div>;
        })}
      </div>
      <span className="canvas-announcement" role="status">
        Report order. {layout.map(panel => panelNames[panel]).join(', ')}
      </span>
    </div>
  </section>;
}
