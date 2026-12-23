import React from 'react';
import type { ClassPreview } from '../../types/runner';

/**
 * Anyone can create a class, so the student decides whether this is really theirs,
 * and knows what its instructor will see, before joining.
 */
export const JoinCheck: React.FC<{ preview: ClassPreview }> = ({ preview }) => (
  <>
    <dl className="join-check">
      <div><dt>Class</dt><dd>{preview.name}</dd></div>
      <div><dt>Instructor</dt><dd>{preview.instructor_name}</dd></div>
      <div><dt>Email</dt><dd>{preview.instructor_email}</dd></div>
    </dl>
    <p>This instructor will see your name, email and all your attempts with their code, including free practice and attempts from before you joined.</p>
    <p>Join only if this is your instructor. You can leave the class at any time on your progress page.</p>
  </>
);
