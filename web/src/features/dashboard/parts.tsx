import React from 'react';
import { BarChart3, Table as TableIcon } from 'lucide-react';

/** Building blocks shared by the student and the instructor dashboard. */

export const Card: React.FC<{ title: string; actions?: React.ReactNode; children: React.ReactNode }> = ({ title, actions, children }) => (
  <section className="card" aria-label={title}>
    <div className="card-head">
      <h2>{title}</h2>
      {actions}
    </div>
    {children}
  </section>
);

export type View = 'chart' | 'table';

export const ViewSwitch: React.FC<{ view: View; onChange: (view: View) => void }> = ({ view, onChange }) => (
  <div className="segmented" role="group" aria-label="Show as">
    <button type="button" aria-pressed={view === 'chart'} onClick={() => onChange('chart')}>
      <BarChart3 size={14} /> Chart
    </button>
    <button type="button" aria-pressed={view === 'table'} onClick={() => onChange('table')}>
      <TableIcon size={14} /> Table
    </button>
  </div>
);

/** A bar as long as its share of the largest value. The number is always written next to it. */
export const Bar: React.FC<{ value: number; max: number; tone?: Tone }> = ({ value, max, tone = 'accent' }) => (
  <div className="bar" data-tone={tone} aria-hidden="true">
    <span style={{ width: `${Math.max(8, Math.round((value / Math.max(1, max)) * 100))}%` }} />
  </div>
);

export type Tone = 'accent' | 'success' | 'warning';

export const DataTable: React.FC<{ head: React.ReactNode[]; children: React.ReactNode }> = ({ head, children }) => (
  <div className="table-wrap" tabIndex={0}>
    <table>
      <thead>
        <tr>{head.map((cell, index) => <th key={index} scope="col">{cell}</th>)}</tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  </div>
);
