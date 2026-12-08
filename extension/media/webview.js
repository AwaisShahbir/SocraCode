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

  function createCodeBlock(codeText) {
    const pre = el('pre', 'code-block');
    const code = el('code', '', codeText);
    pre.appendChild(code);
    return pre;
  }

  function renderHintContent(hint, state) {
    const body = el('div', 'hint-body');
    body.appendChild(el('p', 'hint-text', hint.text));

    if (hint.example_code) {
      body.appendChild(createCodeBlock(hint.example_code));
    }
    if (hint.solution_code) {
      body.appendChild(createCodeBlock(hint.solution_code));
    }
    if (hint.explanation) {
      const exp = el('p', 'hint-text', hint.explanation);
      exp.style.marginTop = '6px';
      body.appendChild(exp);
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
          ? 'Disabled by assignment limit'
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
      createButton('Re-run code', 'helpMe', 'btn btn-secondary', {
        disabled: isLoading,
        style: 'flex:1;',
      })
    );
    area.appendChild(row);
    return area;
  }

  function renderDialogs(state) {
    if (state.showLevel5Confirm) {
      const dlg = el('div', 'panel-dialog');
      dlg.setAttribute('role', 'alertdialog');
      dlg.setAttribute('aria-labelledby', 'level5-dialog-title');

      const title = el('h3', '', 'Reveal Level 5 full solution?');
      title.id = 'level5-dialog-title';
      dlg.appendChild(title);
      dlg.appendChild(
        el(
          'p',
          '',
          'Trying one more edit with the Level 4 example usually helps you retain the concept better.'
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

      const title = el('h3', '', 'Mark attempt as fixed');
      title.id = 'resolve-dialog-title';
      dlg.appendChild(title);
      dlg.appendChild(el('p', '', 'What was the bug, and why did it happen? (Optional)'));

      const textarea = el('textarea', 'reflection-input');
      textarea.id = 'reflection-textarea';
      textarea.placeholder = 'e.g. Off-by-one loop bound ran past the last index.';
      dlg.appendChild(textarea);

      const row = el('div', 'action-row');
      row.appendChild(
        createButton('Save & mark fixed', 'submitResolve', 'btn btn-primary', {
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
      outputChunks.push('Stderr:\n' + run.stderr.trim());
    }
    if (run.stdout && run.stdout.trim()) {
      outputChunks.push('Stdout:\n' + run.stdout.trim());
    }
    if (outputChunks.length === 0) {
      outputChunks.push('(No output produced)');
    }

    const details = el('details', 'run-details');
    details.appendChild(
      el(
        'summary',
        '',
        'Local run output (exit ' + String(run.exit_code) + ', ' + String(run.duration_ms) + 'ms)'
      )
    );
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
        ? 'Could not complete request'
        : state.status === 'clean_run'
        ? 'Program passed locally'
        : state.status === 'resolved'
        ? 'Marked as fixed'
        : state.user
        ? 'Signed in as ' + state.user.name
        : 'Free practice (Local)';

    const banner = el('div', bannerClass);
    banner.appendChild(el('div', 'status-title', bannerTitle));
    banner.appendChild(el('div', '', state.errorMessage || state.statusMessage || ''));

    const footer = el('footer', 'privacy-footer');
    footer.appendChild(document.createTextNode(String(state.privacySummary || '') + ' '));
    footer.appendChild(createButton('Review extension settings', 'openSettings', 'link-btn'));

    const fragment = document.createDocumentFragment();
    fragment.appendChild(header);
    fragment.appendChild(banner);
    fragment.appendChild(renderPrimaryActions(state));

    const dialog = renderDialogs(state);
    if (dialog) fragment.appendChild(dialog);

    const ladder = renderLadder(state);
    if (ladder) fragment.appendChild(ladder);

    const runDetails = renderRunDetails(state);
    if (runDetails) fragment.appendChild(runDetails);

    fragment.appendChild(footer);
    root.replaceChildren(fragment);

    // Default focus on "Keep trying" when Level 5 confirmation opens (Section 9.4)
    if (state.showLevel5Confirm) {
      document.getElementById('btn-keep-trying')?.focus();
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
      if (latestHint) {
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

    if (action === 'submitResolve') {
      const textarea = document.getElementById('reflection-textarea');
      const reflection = textarea instanceof HTMLTextAreaElement ? textarea.value : '';
      vscode.postMessage({ type: 'submitResolve', reflection });
      return;
    }

    vscode.postMessage({ type: action });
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
