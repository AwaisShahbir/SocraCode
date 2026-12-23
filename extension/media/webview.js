(function () {
  // Acquire VS Code webview messaging handle
  // @ts-expect-error acquireVsCodeApi is injected by VS Code webview host
  const vscode = acquireVsCodeApi();
  const root = document.getElementById('app-root');
  const liveRegion = document.getElementById('live-announcer');

  const LEVEL_TITLES = [
    { level: 1, title: 'Guiding question' },
    { level: 2, title: 'Concept' },
    { level: 3, title: 'Location' },
    { level: 4, title: 'Similar example' },
    { level: 5, title: 'Full solution' },
  ];

  let lastAnnouncedKey = '';

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function createButton(label, action, className, options) {
    const btn = el('button', className || 'btn btn-secondary', label);
    btn.type = 'button';
    btn.dataset.action = action;
    if (options) {
      if (options.id) btn.id = options.id;
      if (options.title) btn.title = options.title;
      if (options.ariaLabel) btn.setAttribute('aria-label', options.ariaLabel);
      if (options.disabled) btn.disabled = true;
      if (options.style) btn.setAttribute('style', options.style);
      if (options.dataset) {
        for (const [k, v] of Object.entries(options.dataset)) {
          btn.dataset[k] = String(v);
        }
      }
    }
    return btn;
  }

  /** Hint text marks code with `backticks`: show those parts as code. */
  function textWithCode(text) {
    const node = el('p', 'hint-text');
    String(text)
      .split(/`([^`\n]+)`/)
      .forEach((part, index) => {
        node.appendChild(index % 2 ? el('code', 'inline-code', part) : document.createTextNode(part));
      });
    return node;
  }

  function createCodeBlock(codeText) {
    const pre = el('pre', 'code-block');
    const code = el('code', '', codeText);
    pre.appendChild(code);
    return pre;
  }

  function applyButton(hint, teacher) {
    return createButton('Use this code in my file', 'applySolution', 'btn btn-secondary btn-compact apply-btn', {
      dataset: { hintId: hint.hint_id, teacher: String(teacher) },
    });
  }

  function renderHintContent(hint, state) {
    const body = el('div', 'hint-body');
    body.appendChild(textWithCode(hint.text));

    if (hint.example_code) {
      body.appendChild(createCodeBlock(hint.example_code));
    }
    if (hint.solution_code) {
      body.appendChild(el('h4', 'hint-heading', 'Corrected program'));
      body.appendChild(createCodeBlock(hint.solution_code));
      body.appendChild(applyButton(hint, false));
    }
    if (hint.explanation) {
      const exp = textWithCode(hint.explanation);
      exp.style.marginTop = '6px';
      body.appendChild(exp);
    }
    if (hint.teacher_solution_code) {
      body.appendChild(el('h4', 'hint-heading', "Your instructor's solution"));
      body.appendChild(createCodeBlock(hint.teacher_solution_code));
      body.appendChild(applyButton(hint, true));
    }

    const tools = el('div', 'hint-tools');
    if (
      hint.level >= 3 &&
      state.attempt &&
      typeof state.attempt.buggy_line === 'number' &&
      state.attempt.buggy_line > 0
    ) {
      tools.appendChild(
        createButton(
          'Go to line ' + String(state.attempt.buggy_line),
          'goToLine',
          'btn btn-secondary btn-compact',
          { dataset: { line: String(state.attempt.buggy_line) } }
        )
      );
    } else {
      tools.appendChild(el('span'));
    }

    if (state.feedbackSent && state.feedbackSent[hint.hint_id]) {
      tools.appendChild(el('span', 'feedback-group', 'Feedback saved'));
    } else {
      const fbGroup = el('span', 'feedback-group');
      fbGroup.appendChild(el('span', '', 'Helpful?'));
      fbGroup.appendChild(
        createButton('Yes', 'feedback', 'btn btn-secondary btn-compact', {
          ariaLabel: 'Mark hint helpful',
          dataset: { hintId: hint.hint_id, helpful: 'true' },
        })
      );
      fbGroup.appendChild(
        createButton('No', 'feedback', 'btn btn-secondary btn-compact', {
          ariaLabel: 'Mark hint not helpful',
          dataset: { hintId: hint.hint_id, helpful: 'false' },
        })
      );
      tools.appendChild(fbGroup);
    }

    body.appendChild(tools);
    return body;
  }

  function renderLadder(state) {
    const attempt = state.attempt;
    if (!attempt) return null;

    const hintByLevel = new Map();
    for (const h of state.hints || []) {
      hintByLevel.set(h.level, h);
    }

    const section = el('section', 'ladder');
    section.setAttribute('aria-label', 'Hint ladder');

    const heading = el('div', 'ladder-heading');
    heading.appendChild(el('span', '', 'Hint ladder (' + String(attempt.language).toUpperCase() + ')'));
    heading.appendChild(
      el('span', '', 'Level ' + String(attempt.current_level) + ' of ' + String(attempt.max_level_allowed))
    );
    section.appendChild(heading);

    for (const meta of LEVEL_TITLES) {
      const hint = hintByLevel.get(meta.level);
      const isCurrent = attempt.current_level === meta.level;
      const isOverCap = meta.level > attempt.max_level_allowed;
      const titleLabel = String(meta.level) + '. ' + meta.title;

      if (hint) {
        const badgeText = isCurrent ? 'Current' : 'Done';
        const badgeClass = isCurrent ? 'step-badge current' : 'step-badge done';

        if (isCurrent) {
          const card = el('div', 'step-card current');
          const header = el('div', 'step-header');
          header.appendChild(el('span', 'step-title', titleLabel));
          header.appendChild(el('span', badgeClass, badgeText));
          card.appendChild(header);
          card.appendChild(renderHintContent(hint, state));
          section.appendChild(card);
        } else {
          const details = el('details', 'step-card');
          const summary = el('summary', 'step-header');
          summary.style.cursor = 'pointer';
          summary.appendChild(el('span', 'step-title', titleLabel));
          summary.appendChild(el('span', badgeClass, badgeText));
          details.appendChild(summary);
          details.appendChild(renderHintContent(hint, state));
          section.appendChild(details);
        }
      } else {
        const lockReason = isOverCap
          ? 'Not available in this assignment'
          : 'Unlocks after level ' + String(meta.level - 1);
        const card = el('div', 'step-card locked');
        card.setAttribute('aria-disabled', 'true');
        const header = el('div', 'step-header');
        header.appendChild(el('span', 'step-title', titleLabel));
        header.appendChild(el('span', 'step-badge', 'Locked'));
        card.appendChild(header);
        card.appendChild(el('div', 'step-locked-reason', lockReason));
        section.appendChild(card);
      }
    }

    return section;
  }

  function renderPrimaryActions(state) {
    const isLoading = state.status === 'loading';
    const attempt = state.attempt;
    const area = el('div', 'primary-action-area');

    if (!attempt || state.status === 'resolved' || state.status === 'clean_run') {
      area.appendChild(createButton('Help me', 'helpMe', 'btn btn-primary', { disabled: isLoading }));
      if (attempt && state.status !== 'resolved') {
        area.appendChild(
          createButton('Mark as fixed', 'openResolvePrompt', 'btn btn-secondary', { disabled: isLoading })
        );
      }
      if (!state.assignment && state.user && !attempt) {
        area.appendChild(createButton('Open an assignment', 'openAssignment', 'btn btn-secondary', { disabled: isLoading }));
      }
      return area;
    }

    if (attempt.current_level < attempt.max_level_allowed) {
      const nextLabel = attempt.current_level === 4 ? 'Show full solution' : 'Get next hint';
      area.appendChild(createButton(nextLabel, 'nextHint', 'btn btn-primary', { disabled: isLoading }));
    }

    const row = el('div', 'action-row');
    row.appendChild(
      createButton('Mark as fixed', 'openResolvePrompt', 'btn btn-secondary', {
        disabled: isLoading,
        style: 'flex:1;',
      })
    );
    row.appendChild(
      createButton('Run again', 'helpMe', 'btn btn-secondary', {
        disabled: isLoading,
        style: 'flex:1;',
      })
    );
    area.appendChild(row);
    return area;
  }

  function renderAssignment(state) {
    const assignment = state.assignment;
    if (!assignment) return null;
    const card = el('section', 'assignment');
    card.setAttribute('aria-label', 'Assignment');
    const head = el('div', 'step-header');
    head.appendChild(el('span', 'step-title', assignment.title));
    head.appendChild(
      createButton('Close', 'closeAssignment', 'btn btn-secondary btn-compact', {
        ariaLabel: 'Close the assignment',
        title: 'Your file stays. Hints then count as free practice.',
      })
    );
    card.appendChild(head);
    card.appendChild(el('p', 'hint-text', assignment.description));
    if (assignment.constraints) card.appendChild(el('p', 'hint-text', 'Rules: ' + assignment.constraints));
    card.appendChild(el('p', 'step-locked-reason', 'Hints up to level ' + String(assignment.max_level_allowed)));
    return card;
  }

  function inputField(id, label, note, value) {
    const field = el('div', 'field');
    const caption = el('label', '', label);
    caption.htmlFor = id;
    const box = el('textarea', 'text-input');
    box.id = id;
    box.rows = 3;
    box.spellcheck = false;
    box.value = value;
    box.setAttribute('aria-describedby', id + '-note');
    const help = el('div', 'step-locked-reason', note);
    help.id = id + '-note';
    field.append(caption, box, help);
    return field;
  }

  function renderRunInput(state) {
    if (!state.fileKey) return null;
    const details = el('details', 'run-details');
    details.id = 'run-input';
    details.dataset.file = state.fileKey;
    details.open = Boolean(state.askForInput || state.runInput.stdin || state.runInput.expected);
    details.appendChild(el('summary', '', 'Input and correct output'));
    details.appendChild(
      inputField('run-stdin', 'Program input', 'What you would type while the program runs, one answer per line.', state.runInput.stdin)
    );
    details.appendChild(
      inputField(
        'run-expected',
        'Correct output',
        'For a program that runs but gives a wrong result: type everything it should print.',
        state.runInput.expected
      )
    );
    return details;
  }

  /** The panel is drawn again after every change. Keep what the student typed, opened and focused. */
  function rememberScreen() {
    const active = document.activeElement;
    const isText = active instanceof HTMLTextAreaElement;
    return {
      file: document.getElementById('run-input')?.dataset.file,
      texts: [...document.querySelectorAll('textarea')].map((box) => [box.id, box.value]),
      open: [...document.querySelectorAll('details[id]')].map((item) => [item.id, item.open]),
      focus: active && root.contains(active) ? { id: active.id, action: active.dataset.action, hintId: active.dataset.hintId } : null,
      caret: isText ? [active.selectionStart, active.selectionEnd] : null,
    };
  }

  function restoreScreen(before, state) {
    const sameFile = before.file === state.fileKey;
    for (const [id, open] of before.open) {
      const item = document.getElementById(id);
      if (item && (sameFile || id !== 'run-input')) item.open = item.open || open;
    }
    for (const [id, value] of before.texts) {
      const box = document.getElementById(id);
      if (box && (sameFile || !id.startsWith('run-'))) box.value = value;
    }
    if (!before.focus) return;
    const { id, action, hintId } = before.focus;
    const next = id
      ? document.getElementById(id)
      : [...document.querySelectorAll('[data-action]')].find((b) => b.dataset.action === action && b.dataset.hintId === hintId);
    next?.focus({ preventScroll: true });
    if (before.caret && next instanceof HTMLTextAreaElement) next.setSelectionRange(before.caret[0], before.caret[1]);
  }

  function renderDialogs(state) {
    if (state.showLevel5Confirm) {
      const dlg = el('div', 'panel-dialog');
      dlg.setAttribute('role', 'alertdialog');
      dlg.setAttribute('aria-labelledby', 'level5-dialog-title');

      const title = el('h3', '', 'Show the full solution?');
      title.id = 'level5-dialog-title';
      dlg.appendChild(title);
      dlg.appendChild(
        el(
          'p',
          '',
          'You learn more when you find the fix yourself. The similar example in level 4 shows the same kind of mistake.'
        )
      );

      const row = el('div', 'action-row');
      row.appendChild(
        createButton('Keep trying', 'cancelLevel5', 'btn btn-primary', {
          id: 'btn-keep-trying',
          style: 'flex:1;min-height:32px;',
        })
      );
      row.appendChild(
        createButton('Show solution', 'confirmLevel5', 'btn btn-secondary', {
          style: 'flex:1;',
        })
      );
      dlg.appendChild(row);
      return dlg;
    }

    if (state.showReflectionBox) {
      const dlg = el('div', 'panel-dialog');
      dlg.setAttribute('role', 'dialog');
      dlg.setAttribute('aria-labelledby', 'resolve-dialog-title');

      const title = el('h3', '', 'Your program works?');
      title.id = 'resolve-dialog-title';
      dlg.appendChild(title);
      dlg.appendChild(el('p', '', 'What was the bug, and why did it happen? (Optional)'));

      const textarea = el('textarea', 'reflection-input');
      textarea.id = 'reflection-textarea';
      textarea.setAttribute('aria-label', 'What was the bug, and why did it happen?');
      textarea.placeholder = 'For example: the loop ran one step too far.';
      dlg.appendChild(textarea);

      const row = el('div', 'action-row');
      row.appendChild(
        createButton('Mark as fixed', 'submitResolve', 'btn btn-primary', {
          style: 'flex:1;min-height:32px;',
        })
      );
      row.appendChild(createButton('Cancel', 'cancelResolvePrompt', 'btn btn-secondary'));
      dlg.appendChild(row);
      return dlg;
    }

    return null;
  }

  function renderRunDetails(state) {
    const run = state.lastRun;
    if (!run) return null;

    const outputChunks = [];
    if (run.stderr && run.stderr.trim()) {
      outputChunks.push('Errors:\n' + run.stderr.trim());
    }
    if (run.stdout && run.stdout.trim()) {
      outputChunks.push('Output:\n' + run.stdout.trim());
    }
    if (outputChunks.length === 0) {
      outputChunks.push('The program printed nothing.');
    }

    const details = el('details', 'run-details');
    details.id = 'run-output';
    details.appendChild(el('summary', '', 'Output of the last run (' + (run.duration_ms / 1000).toFixed(1) + ' s)'));
    const pre = el('pre', 'code-block', outputChunks.join('\n\n'));
    details.appendChild(pre);
    return details;
  }

  function render(state) {
    if (!root) return;

    const fileLabel = state.activeFileName
      ? state.activeFileName + (state.activeLanguage ? ' (' + state.activeLanguage + ')' : '')
      : 'No supported file focused';

    const header = el('header', 'header');
    const headerTop = el('div', 'header-top');
    const titleGroup = el('div', 'title-group');
    titleGroup.appendChild(el('span', 'brand', 'SocraCode'));
    titleGroup.appendChild(el('span', 'file-meta', fileLabel));
    headerTop.appendChild(titleGroup);

    const headerActions = el('div', 'header-actions');
    if (state.user) {
      headerActions.appendChild(
        createButton('Sign out', 'signOut', 'btn btn-secondary btn-compact', {
          title: 'Signed in as ' + state.user.email,
        })
      );
    } else {
      headerActions.appendChild(
        createButton('Sign in', 'signIn', 'btn btn-secondary btn-compact')
      );
    }
    headerActions.appendChild(
      createButton('Settings', 'openSettings', 'btn btn-secondary btn-compact')
    );
    headerTop.appendChild(headerActions);
    header.appendChild(headerTop);

    const bannerClass =
      state.status === 'error'
        ? 'status-banner error'
        : state.status === 'clean_run' || state.status === 'resolved'
        ? 'status-banner success'
        : 'status-banner';

    const bannerTitle =
      state.status === 'loading'
        ? 'Working...'
        : state.status === 'error'
        ? 'Something is in the way'
        : state.status === 'clean_run'
        ? 'Program finished'
        : state.status === 'resolved'
        ? 'Marked as fixed'
        : state.user
        ? state.askForInput
          ? 'Your program needs input'
          : 'Signed in as ' + state.user.name
        : 'Signed out';

    const banner = el('div', bannerClass);
    banner.appendChild(el('div', 'status-title', bannerTitle));
    banner.appendChild(el('div', '', state.errorMessage || state.statusMessage || ''));

    const footer = el('footer', 'privacy-footer');
    footer.appendChild(document.createTextNode(String(state.privacySummary || '') + ' '));
    footer.appendChild(createButton('Review extension settings', 'openSettings', 'link-btn'));

    const fragment = document.createDocumentFragment();
    fragment.appendChild(header);
    fragment.appendChild(banner);
    const assignment = renderAssignment(state);
    if (assignment) fragment.appendChild(assignment);
    fragment.appendChild(renderPrimaryActions(state));
    const runInput = renderRunInput(state);
    if (runInput) fragment.appendChild(runInput);

    const dialog = renderDialogs(state);
    if (dialog) fragment.appendChild(dialog);

    const ladder = renderLadder(state);
    if (ladder) fragment.appendChild(ladder);

    const runDetails = renderRunDetails(state);
    if (runDetails) fragment.appendChild(runDetails);

    fragment.appendChild(footer);
    const before = rememberScreen();
    root.replaceChildren(fragment);
    restoreScreen(before, state);

    // Default focus on "Keep trying" when Level 5 confirmation opens (Section 9.4)
    if (state.showLevel5Confirm) {
      document.getElementById('btn-keep-trying')?.focus();
    } else if (state.askForInput) {
      document.getElementById('run-stdin')?.focus();
    } else if (state.showReflectionBox) {
      document.getElementById('reflection-textarea')?.focus();
    }

    // Polite screen-reader announcement when hint or terminal state changes
    const announceKey = [
      state.status,
      state.hints ? state.hints.length : 0,
      state.errorMessage || '',
      state.showLevel5Confirm ? 'confirm5' : '',
    ].join(':');
    if (liveRegion && announceKey !== lastAnnouncedKey) {
      lastAnnouncedKey = announceKey;
      const latestHint =
        state.hints && state.hints.length > 0 ? state.hints[state.hints.length - 1] : null;
      if (latestHint && state.status === 'active') {
        liveRegion.textContent =
          'Level ' + String(latestHint.level) + ' ' + latestHint.level_name + ': ' + latestHint.text;
      } else {
        liveRegion.textContent = state.errorMessage || state.statusMessage || '';
      }
    }
  }

  document.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) {
      return;
    }
    const button = target.closest('[data-action]');
    if (!button) {
      return;
    }
    const action = button.getAttribute('data-action');
    if (!action) {
      return;
    }

    if (action === 'goToLine') {
      const lineNumber = Number(button.getAttribute('data-line') || '0');
      if (lineNumber > 0) {
        vscode.postMessage({ type: 'goToLine', lineNumber });
      }
      return;
    }

    if (action === 'feedback') {
      const hintId = button.getAttribute('data-hint-id') || '';
      const helpful = button.getAttribute('data-helpful') === 'true';
      vscode.postMessage({ type: 'sendFeedback', hintId, helpful });
      return;
    }

    if (action === 'applySolution') {
      vscode.postMessage({
        type: 'applySolution',
        hintId: button.getAttribute('data-hint-id') || '',
        teacher: button.getAttribute('data-teacher') === 'true',
      });
      return;
    }

    if (action === 'submitResolve') {
      const textarea = document.getElementById('reflection-textarea');
      const reflection = textarea instanceof HTMLTextAreaElement ? textarea.value : '';
      vscode.postMessage({ type: 'submitResolve', reflection });
      return;
    }

    vscode.postMessage({ type: action });
  });

  document.addEventListener('input', (event) => {
    const box = event.target;
    if (!(box instanceof HTMLTextAreaElement) || !box.id.startsWith('run-')) return;
    vscode.postMessage({
      type: 'setRunInput',
      fileKey: document.getElementById('run-input').dataset.file,
      stdin: document.getElementById('run-stdin').value,
      expected: document.getElementById('run-expected').value,
    });
  });

  window.addEventListener('message', (event) => {
    if (
      event.origin &&
      event.origin !== window.location.origin &&
      !event.origin.startsWith('vscode-webview://')
    ) {
      return;
    }
    const message = event.data;
    if (message && message.type === 'stateUpdate') {
      render(message.state);
    }
  });

  vscode.postMessage({ type: 'ready' });
})();
