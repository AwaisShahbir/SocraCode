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

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderHintContent(hint, state) {
    const parts = [];
    parts.push('<div class="hint-body">');
    parts.push('<p class="hint-text">' + escapeHtml(hint.text) + '</p>');

    if (hint.example_code) {
      parts.push('<pre class="code-block"><code>' + escapeHtml(hint.example_code) + '</code></pre>');
    }
    if (hint.solution_code) {
      parts.push('<pre class="code-block"><code>' + escapeHtml(hint.solution_code) + '</code></pre>');
    }
    if (hint.explanation) {
      parts.push('<p class="hint-text" style="margin-top:6px;">' + escapeHtml(hint.explanation) + '</p>');
    }

    parts.push('<div class="hint-tools">');
    if (
      hint.level >= 3 &&
      state.attempt &&
      typeof state.attempt.buggy_line === 'number' &&
      state.attempt.buggy_line > 0
    ) {
      parts.push(
        '<button type="button" class="btn btn-secondary btn-compact" data-action="goToLine" data-line="' +
          String(state.attempt.buggy_line) +
          '">Go to line ' +
          String(state.attempt.buggy_line) +
          '</button>'
      );
    } else {
      parts.push('<span></span>');
    }

    if (state.feedbackSent && state.feedbackSent[hint.hint_id]) {
      parts.push('<span class="feedback-group">Feedback saved</span>');
    } else {
      parts.push(
        '<span class="feedback-group">' +
          '<span>Helpful?</span>' +
          '<button type="button" class="btn btn-secondary btn-compact" aria-label="Mark hint helpful" data-action="feedback" data-hint-id="' +
          escapeHtml(hint.hint_id) +
          '" data-helpful="true">Yes</button>' +
          '<button type="button" class="btn btn-secondary btn-compact" aria-label="Mark hint not helpful" data-action="feedback" data-hint-id="' +
          escapeHtml(hint.hint_id) +
          '" data-helpful="false">No</button>' +
          '</span>'
      );
    }
    parts.push('</div></div>');
    return parts.join('');
  }

  function renderLadder(state) {
    const attempt = state.attempt;
    if (!attempt) {
      return '';
    }

    const hintByLevel = new Map();
    for (const h of state.hints || []) {
      hintByLevel.set(h.level, h);
    }

    const items = LEVEL_TITLES.map((meta) => {
      const hint = hintByLevel.get(meta.level);
      const isCurrent = attempt.current_level === meta.level;
      const isDone = Boolean(hint) && !isCurrent;
      const isOverCap = meta.level > attempt.max_level_allowed;

      if (hint) {
        const cardClass = isCurrent ? 'step-card current' : 'step-card';
        const badgeText = isCurrent ? 'Current' : 'Done';
        const badgeClass = isCurrent ? 'step-badge current' : 'step-badge done';

        if (isCurrent) {
          return (
            '<div class="' +
            cardClass +
            '">' +
            '<div class="step-header">' +
            '<span class="step-title">' +
            String(meta.level) +
            '. ' +
            escapeHtml(meta.title) +
            '</span>' +
            '<span class="' +
            badgeClass +
            '">' +
            badgeText +
            '</span>' +
            '</div>' +
            renderHintContent(hint, state) +
            '</div>'
          );
        }

        return (
          '<details class="' +
          cardClass +
          '">' +
          '<summary class="step-header" style="cursor:pointer;">' +
          '<span class="step-title">' +
          String(meta.level) +
          '. ' +
          escapeHtml(meta.title) +
          '</span>' +
          '<span class="' +
          badgeClass +
          '">' +
          badgeText +
          '</span>' +
          '</summary>' +
          renderHintContent(hint, state) +
          '</details>'
        );
      }

      const lockReason = isOverCap
        ? 'Disabled by assignment limit'
        : 'Unlocks after level ' + String(meta.level - 1);

      return (
        '<div class="step-card locked" aria-disabled="true">' +
        '<div class="step-header">' +
        '<span class="step-title">' +
        String(meta.level) +
        '. ' +
        escapeHtml(meta.title) +
        '</span>' +
        '<span class="step-badge">Locked</span>' +
        '</div>' +
        '<div class="step-locked-reason">' +
        escapeHtml(lockReason) +
        '</div>' +
        '</div>'
      );
    });

    return (
      '<section class="ladder" aria-label="Hint ladder">' +
      '<div class="ladder-heading">' +
      '<span>Hint ladder (' +
      escapeHtml(attempt.language.toUpperCase()) +
      ')</span>' +
      '<span>Level ' +
      String(attempt.current_level) +
      ' of ' +
      String(attempt.max_level_allowed) +
      '</span>' +
      '</div>' +
      items.join('') +
      '</section>'
    );
  }

  function renderPrimaryActions(state) {
    const isLoading = state.status === 'loading';
    const attempt = state.attempt;
    const html = ['<div class="primary-action-area">'];

    if (!attempt || state.status === 'resolved' || state.status === 'clean_run') {
      html.push(
        '<button type="button" class="btn btn-primary" data-action="helpMe" ' +
          (isLoading ? 'disabled' : '') +
          '>Help me</button>'
      );
      if (attempt && state.status !== 'resolved') {
        html.push(
          '<button type="button" class="btn btn-secondary" data-action="openResolvePrompt" ' +
            (isLoading ? 'disabled' : '') +
            '>Mark as fixed</button>'
        );
      }
      html.push('</div>');
      return html.join('');
    }

    const canAdvance = attempt.current_level < attempt.max_level_allowed;
    if (canAdvance) {
      const isAboutToRevealSolution = attempt.current_level === 4;
      const nextLabel = isAboutToRevealSolution ? 'Show full solution' : 'Get next hint';
      html.push(
        '<button type="button" class="btn btn-primary" data-action="nextHint" ' +
          (isLoading ? 'disabled' : '') +
          '>' +
          nextLabel +
          '</button>'
      );
    }

    html.push(
      '<div class="action-row">' +
        '<button type="button" class="btn btn-secondary" style="flex:1;" data-action="openResolvePrompt" ' +
        (isLoading ? 'disabled' : '') +
        '>Mark as fixed</button>' +
        '<button type="button" class="btn btn-secondary" style="flex:1;" data-action="helpMe" ' +
        (isLoading ? 'disabled' : '') +
        '>Re-run code</button>' +
        '</div>'
    );

    html.push('</div>');
    return html.join('');
  }

  function renderDialogs(state) {
    if (state.showLevel5Confirm) {
      return (
        '<div class="panel-dialog" role="alertdialog" aria-labelledby="level5-dialog-title">' +
        '<h3 id="level5-dialog-title">Reveal Level 5 full solution?</h3>' +
        '<p>Trying one more edit with the Level 4 example usually helps you retain the concept better.</p>' +
        '<div class="action-row">' +
        '<button type="button" id="btn-keep-trying" class="btn btn-primary" style="flex:1;min-height:32px;" data-action="cancelLevel5">Keep trying</button>' +
        '<button type="button" class="btn btn-secondary" style="flex:1;" data-action="confirmLevel5">Show solution</button>' +
        '</div>' +
        '</div>'
      );
    }

    if (state.showReflectionBox) {
      return (
        '<div class="panel-dialog" role="dialog" aria-labelledby="resolve-dialog-title">' +
        '<h3 id="resolve-dialog-title">Mark attempt as fixed</h3>' +
        '<p>What was the bug, and why did it happen? (Optional)</p>' +
        '<textarea id="reflection-textarea" class="reflection-input" placeholder="e.g. Off-by-one loop bound ran past the last index."></textarea>' +
        '<div class="action-row">' +
        '<button type="button" class="btn btn-primary" style="flex:1;min-height:32px;" data-action="submitResolve">Save &amp; mark fixed</button>' +
        '<button type="button" class="btn btn-secondary" data-action="cancelResolvePrompt">Cancel</button>' +
        '</div>' +
        '</div>'
      );
    }

    return '';
  }

  function renderRunDetails(state) {
    const run = state.lastRun;
    if (!run) {
      return '';
    }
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
    return (
      '<details class="run-details">' +
      '<summary>Local run output (exit ' +
      String(run.exit_code) +
      ', ' +
      String(run.duration_ms) +
      'ms)</summary>' +
      '<pre class="code-block">' +
      escapeHtml(outputChunks.join('\n\n')) +
      '</pre>' +
      '</details>'
    );
  }

  function render(state) {
    if (!root) {
      return;
    }

    const fileLabel = state.activeFileName
      ? state.activeFileName + (state.activeLanguage ? ' (' + state.activeLanguage + ')' : '')
      : 'No supported file focused';

    const authButton = state.user
      ? '<button type="button" class="btn btn-secondary btn-compact" data-action="signOut" title="Signed in as ' +
        escapeHtml(state.user.email) +
        '">Sign out</button>'
      : '<button type="button" class="btn btn-secondary btn-compact" data-action="signIn">Sign in</button>';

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

    const bannerBody = state.errorMessage || state.statusMessage || '';

    root.innerHTML =
      '<header class="header">' +
      '<div class="header-top">' +
      '<div class="title-group">' +
      '<span class="brand">SocraCode</span>' +
      '<span class="file-meta">' +
      escapeHtml(fileLabel) +
      '</span>' +
      '</div>' +
      '<div class="header-actions">' +
      authButton +
      '<button type="button" class="btn btn-secondary btn-compact" data-action="openSettings">Settings</button>' +
      '</div>' +
      '</div>' +
      '</header>' +
      '<div class="' +
      bannerClass +
      '">' +
      '<div class="status-title">' +
      escapeHtml(bannerTitle) +
      '</div>' +
      '<div>' +
      escapeHtml(bannerBody) +
      '</div>' +
      '</div>' +
      renderPrimaryActions(state) +
      renderDialogs(state) +
      renderLadder(state) +
      renderRunDetails(state) +
      '<footer class="privacy-footer">' +
      escapeHtml(state.privacySummary) +
      ' <button type="button" class="link-btn" data-action="openSettings">Review extension settings</button>' +
      '</footer>';

    // Default focus on "Keep trying" when Level 5 confirmation opens (Section 9.4)
    if (state.showLevel5Confirm) {
      const keepTryingBtn = document.getElementById('btn-keep-trying');
      keepTryingBtn?.focus();
    } else if (state.showReflectionBox) {
      const textarea = document.getElementById('reflection-textarea');
      textarea?.focus();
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
      const latestHint = state.hints && state.hints.length > 0 ? state.hints[state.hints.length - 1] : null;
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
    const message = event.data;
    if (message && message.type === 'stateUpdate') {
      render(message.state);
    }
  });

  vscode.postMessage({ type: 'ready' });
})();
