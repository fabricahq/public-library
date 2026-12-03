// Help is supporting content. Its local view and requests never edit an answer.
const questionHelpViews = new Map(), questionHelpRequests = new Map();
function questionHelpView(n) {
  const key = JSON.stringify([n.question, recommendationText(n)]);
  if (questionHelpViews.get(n.id)?.key !== key) questionHelpViews.set(n.id, {key, mode:null, level:'eli15', step:0});
  return questionHelpViews.get(n.id);
}
function currentQuestionHelp(n) {
  const help = n.help;
  if (!help || help.sourceQuestion !== n.question || help.sourceRecommendation !== recommendationText(n) || help.basedOnRevision > session.revision) return null;
  const seen = new Set(), queue = [n.id];
  while (queue.length) {
    const id = queue.pop();
    if (seen.has(id)) continue;
    seen.add(id);
    if ((answerState[id]?.changedAt ?? session.revision) > help.basedOnRevision) return null;
    queue.push(...deps(get(id)));
  }
  return help;
}
function pendingQuestionHelp(n) {
  return inbox.find(event => event.kind === 'help' && event.nodeId === n.id && event.question === n.question);
}
function questionHelpProgress() {
  const pendingHelp = inbox.filter(event => event.kind === 'help');
  if (!pendingHelp.length || !connected || (!listening && !directDelivery())) return null;
  if (pendingHelp.some(event => ['failed','unknown'].includes(event.delivery?.status))) return null;
  const working = pendingHelp.some(event => event.receivedAt);
  return {activity:working ? 'reviewing' : 'waiting', title:working ? 'Agent is preparing question help' : 'Waiting for the agent to receive your help request',
    description:'Your answers are unchanged. The explanation will appear here when it is ready.'};
}
function questionHelpPrompt(n) {
  return `Use the 5k-grill-me skill to help me understand ${n.id}: ${n.title}. Read references/question-help.md. Prepare ELI-15 (really simple), ELI-18, and a concrete scenario walkthrough in this node's help field for the current revision. Preserve every question, recommendation, answer, and draft. This is not an answer or permission to implement.\n\nSession: ${session.id}\n${bridge?.sessionDir ? 'Canvas files: ' + bridge.sessionDir + '\n' : ''}Question: ${n.question}\nRecommendation: ${recommendationText(n) || '(None)'}\n${pendingQuestionHelp(n) ? 'Acknowledge help receipt: ' + pendingQuestionHelp(n).id + '\n' : ''}\nCurrent design:\n${sessionExport()}`;
}
function questionHelpContent() {
  return '<div id="questionHelp" class="question-help"></div>';
}
function helpParagraphs(paragraphs) {
  return paragraphs.map(text => `<p>${esc(text)}</p>`).join('');
}
function helpVisual(visual) {
  if (!visual) return '';
  return `<figure class="help-visual"><figcaption>${esc(visual.title)}</figcaption><ul>${visual.items.map(item => `<li class="help-visual-${item.state || 'neutral'}"><span class="help-visual-symbol" aria-hidden="true">${item.state === 'included' ? '✓' : item.state === 'excluded' ? '×' : '•'}</span><div><strong>${esc(item.label)}</strong>${item.detail ? `<span>${esc(item.detail)}</span>` : ''}</div>${item.state && item.state !== 'neutral' ? `<small>${item.state === 'included' ? 'Included' : 'Excluded'}</small>` : ''}</li>`).join('')}</ul>${visual.caption ? `<p>${esc(visual.caption)}</p>` : ''}</figure>`;
}
function renderQuestionHelp(n, windowRoot = null, windowMode = null) {
  const root = windowRoot || document.getElementById('questionHelp');
  if (!root || (!windowRoot && selected !== n.id)) return;
  const $ = id => windowRoot ? root.querySelector(`[data-help-control="${id}"]`) : document.getElementById(id);
  n = get(n.id);
  if (!n) return;
  const focused = root.contains(document.activeElement) ? (windowRoot ? document.activeElement.dataset.helpControl : document.activeElement.id) : null;
  const view = questionHelpView(n), help = currentQuestionHelp(n), pendingHelp = pendingQuestionHelp(n), request = questionHelpRequests.get(n.id);
  const opening = windowMode || (innerWidth < 1000 ? view.mode : null);
  const repaint = () => renderQuestionHelp(n, windowRoot, windowMode);
  const close = () => {
    if (windowRoot) closeQuestionHelpWindow(n.id, windowMode);
    else { view.mode=null; repaint(); $(opening === 'simple' ? 'helpSimple' : 'helpWalk')?.focus({preventScroll:true}); }
  };
  let body = '';
  if (opening && !help) {
    const received = pendingHelp?.receivedAt, delivery = pendingHelp?.delivery?.status;
    const canDeliver = bridge && connected && (listening || directDelivery());
    const failed = ['failed','unknown'].includes(delivery) || (request?.error && !pendingHelp);
    const title = request?.busy ? 'Requesting help…' : failed ? 'Help has not arrived yet' : received && canDeliver ? 'The agent is preparing your explanation' : pendingHelp && canDeliver ? 'Waiting for the agent' : n.help ? 'This explanation needs an update' : 'Ask your agent to explain this question';
    const description = failed ? 'You can copy the request into your agent chat. Your answer is unchanged.' : pendingHelp && canDeliver ? 'This panel will update when the agent publishes the explanation. Your answer is unchanged.' : 'Copy the request into your agent chat. The agent can prepare a simpler explanation and a walkthrough for this question.';
    body = `<div class="help-empty" role="status"><h4>${esc(title)}</h4><p>${description}</p>${request?.error ? `<p class="help-error">${esc(request.error)}</p>` : ''}<div class="help-recovery"><button class="text-btn copy-action" id="copyHelpRequest">${copyIcon()}<span>Copy request for agent</span></button>${!request?.busy && !pendingHelp && bridge && connected ? '<button class="secondary" id="retryHelpRequest">Request help</button>' : ''}</div></div>`;
  } else if (opening === 'simple') {
    const explanation = help[view.level];
    body = `<div class="help-level" role="group" aria-label="Explanation level"><button id="helpEli15" aria-pressed="${view.level === 'eli15'}">ELI-15 (really simple)</button><button id="helpEli18" title="More detail, with technical terms explained" aria-pressed="${view.level === 'eli18'}">ELI-18</button></div><div class="help-explanation" aria-live="polite"><h4>${esc(explanation.title)}</h4>${helpParagraphs(explanation.paragraphs)}<div class="help-decision"><strong>What you’re deciding</strong><p>${esc(explanation.decision)}</p></div>${explanation.limits ? `<details class="help-limits"><summary>Limits that still apply</summary><p>${esc(explanation.limits)}</p></details>` : ''}</div><div class="help-footer"><button class="text-btn" id="helpShowExample">Show me an example →</button><button class="secondary" id="helpGotIt">Got it</button></div>`;
  } else if (opening === 'walk') {
    view.step = Math.min(view.step, help.walkthrough.steps.length - 1);
    const steps = help.walkthrough.steps, step = steps[view.step];
    body = `<div class="help-step-heading"><span role="status">Step ${view.step + 1} of ${steps.length}</span><span>${esc(help.walkthrough.title)}</span></div><div class="help-step-progress" aria-hidden="true">${steps.map((_, i) => `<span class="${i <= view.step ? 'visited' : ''}"></span>`).join('')}</div><div class="help-scene" aria-live="polite"><div><h4>${esc(step.title)}</h4>${helpParagraphs(step.paragraphs)}</div>${helpVisual(step.visual)}</div><div class="help-navigation"><button class="secondary" id="helpPrevious" ${view.step === 0 ? 'disabled' : ''}>Previous step</button><button class="secondary" id="helpNext">${view.step === steps.length - 1 ? 'Continue to answer' : 'Next →'}</button></div><div class="help-footer"><button class="text-btn" id="helpShortVersion">Give me the short version</button></div>`;
  }
  const markup = `<div class="question-help-actions"><button id="helpSimple" class="secondary" aria-expanded="${opening === 'simple'}" aria-controls="questionHelpBody"><svg class="fa-icon" aria-hidden="true" viewBox="0 0 448 512"><!--! Font Awesome Free 6.7.2 by @fontawesome - https://fontawesome.com License - https://fontawesome.com/license/free (Icons: CC BY 4.0, Fonts: SIL OFL 1.1, Code: MIT License) Copyright 2024 Fonticons, Inc. --><path d="M152 88a72 72 0 1 1 144 0A72 72 0 1 1 152 88zM39.7 144.5c13-17.9 38-21.8 55.9-8.8L131.8 162c26.8 19.5 59.1 30 92.2 30s65.4-10.5 92.2-30l36.2-26.4c17.9-13 42.9-9 55.9 8.8s9 42.9-8.8 55.9l-36.2 26.4c-13.6 9.9-28.1 18.2-43.3 25l0 36.3-192 0 0-36.3c-15.2-6.7-29.7-15.1-43.3-25L48.5 200.3c-17.9-13-21.8-38-8.8-55.9zm89.8 184.8l60.6 53-26 37.2 24.3 24.3c15.6 15.6 15.6 40.9 0 56.6s-40.9 15.6-56.6 0l-48-48C70 438.6 68.1 417 79.2 401.1l50.2-71.8zm128.5 53l60.6-53 50.2 71.8c11.1 15.9 9.2 37.5-4.5 51.2l-48 48c-15.6 15.6-40.9 15.6-56.6 0s-15.6-40.9 0-56.6L284 419.4l-26-37.2z"/></svg>Wait, what?</button><button id="helpWalk" class="secondary" aria-expanded="${opening === 'walk'}" aria-controls="questionHelpBody"><svg class="fa-icon" aria-hidden="true" viewBox="0 0 320 512"><!--! Font Awesome Free 6.7.2 by @fontawesome - https://fontawesome.com License - https://fontawesome.com/license/free (Icons: CC BY 4.0, Fonts: SIL OFL 1.1, Code: MIT License) Copyright 2024 Fonticons, Inc. --><path d="M160 48a48 48 0 1 1 96 0 48 48 0 1 1 -96 0zM126.5 199.3c-1 .4-1.9 .8-2.9 1.2l-8 3.5c-16.4 7.3-29 21.2-34.7 38.2l-2.6 7.8c-5.6 16.8-23.7 25.8-40.5 20.2s-25.8-23.7-20.2-40.5l2.6-7.8c11.4-34.1 36.6-61.9 69.4-76.5l8-3.5c20.8-9.2 43.3-14 66.1-14c44.6 0 84.8 26.8 101.9 67.9L281 232.7l21.4 10.7c15.8 7.9 22.2 27.1 14.3 42.9s-27.1 22.2-42.9 14.3L247 287.3c-10.3-5.2-18.4-13.8-22.8-24.5l-9.6-23-19.3 65.5 49.5 54c5.4 5.9 9.2 13 11.2 20.8l23 92.1c4.3 17.1-6.1 34.5-23.3 38.8s-34.5-6.1-38.8-23.3l-22-88.1-70.7-77.1c-14.8-16.1-20.3-38.6-14.7-59.7l16.9-63.5zM68.7 398l25-62.4c2.1 3 4.5 5.8 7 8.6l40.7 44.4-14.5 36.2c-2.4 6-6 11.5-10.6 16.1L54.6 502.6c-12.5 12.5-32.8 12.5-45.3 0s-12.5-32.8 0-45.3L68.7 398z"/></svg>Walk me through it</button></div>${opening ? `<section id="questionHelpBody" class="question-help-body" aria-labelledby="questionHelpTitle"><div class="question-help-heading"><h3 id="questionHelpTitle" tabindex="-1">${opening === 'simple' ? 'The same question, more simply' : 'Walk through a scenario'}</h3><button id="helpClose" aria-label="Close question help">×</button></div><div class="question-help-content">${body}</div><p class="help-disclaimer">Explanation only. Your answer has not changed.</p></section>` : ''}`;
  const template = document.createElement('template');
  template.innerHTML = markup;
  if (windowRoot) {
    template.content.querySelector('.question-help-actions').remove();
    template.content.querySelector('#helpClose').remove();
    for (const element of template.content.querySelectorAll('[id]')) {
      const id = element.id; element.dataset.helpControl = id; element.id = windowRoot.id + '-' + id;
    }
    template.content.querySelector('section').setAttribute('aria-labelledby', windowRoot.id + '-questionHelpTitle');
    const context = document.createElement('div'); context.className='help-window-context';
    context.innerHTML = `<strong>${esc(n.id)} · ${esc(n.title)}</strong><details><summary>Original question</summary><div class="rich-text">${richText(n.question)}</div></details>`;
    template.content.prepend(context);
  }
  root.replaceChildren(template.content);
  if (!windowRoot && innerWidth >= 1000) {
    for (const id of ['helpSimple','helpWalk']) {
      $(id).removeAttribute('aria-expanded'); $(id).removeAttribute('aria-controls');
      $(id).title = 'Open in a canvas window';
    }
  }
  const toggle = mode => {
    if (innerWidth >= 1000) { openQuestionHelpWindow(n, mode); return; }
    const closing = view.mode === mode; view.mode = closing ? null : mode;
    repaint();
    if (closing) $(mode === 'simple' ? 'helpSimple' : 'helpWalk').focus({preventScroll:true});
    else {
      $('questionHelpTitle').focus({preventScroll:true});
      if (innerWidth <= 650) $('questionHelpBody').scrollIntoView({block:'start',behavior:'instant'});
      if (!currentQuestionHelp(n) && !pendingQuestionHelp(n) && !questionHelpRequests.get(n.id)?.busy && bridge && connected) requestQuestionHelp(n);
    }
  };
  if (!windowRoot) { $('helpSimple').onclick = () => toggle('simple'); $('helpWalk').onclick = () => toggle('walk'); }
  if (opening) {
    if ($('helpClose')) $('helpClose').onclick = close;
    root.onkeydown = event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); if (windowRoot && maximizedArtifactId === questionHelpWindowId(n.id, windowMode)) restoreMaximizedArtifact(); else close(); } };
  } else root.onkeydown = null;
  if ($('copyHelpRequest')) $('copyHelpRequest').onclick = () => copyReply(questionHelpPrompt(n), $('copyHelpRequest'), {subject:'help request'});
  if ($('retryHelpRequest')) $('retryHelpRequest').onclick = () => requestQuestionHelp(n);
  if ($('helpEli15')) {
    for (const [id,level] of [['helpEli15','eli15'],['helpEli18','eli18']]) $(id).onclick = () => { view.level=level; repaint(); $(id).focus({preventScroll:true}); };
    $('helpShowExample').onclick = () => toggle('walk');
    $('helpGotIt').onclick = close;
  }
  if ($('helpNext')) {
    $('helpPrevious').onclick = () => {view.step--; repaint(); $('helpNext').focus({preventScroll:true});};
    $('helpNext').onclick = () => {
      if (view.step === help.walkthrough.steps.length - 1) {
        close();
        if (selected !== n.id) select(n.id);
        const target = document.getElementById('draft') || document.getElementById('recommendationTab') || document.getElementById('editAnswer') || document.getElementById('helpWalk');
        target.focus({preventScroll:true}); target.scrollIntoView({block:'nearest',behavior:'instant'});
      } else { view.step++; repaint(); $('helpNext').focus({preventScroll:true}); }
    };
    $('helpShortVersion').onclick = () => toggle('simple');
  }
  if (focused && $(focused)) $(focused).focus({preventScroll:true});
}
async function requestQuestionHelp(n) {
  const key = JSON.stringify([n.question, session.revision]);
  let request = questionHelpRequests.get(n.id);
  if (request?.busy) return;
  if (!request || request.key !== key) request = {key, id:crypto.randomUUID()};
  request.busy=true; request.error=null; questionHelpRequests.set(n.id,request); renderQuestionHelp(n); renderArtifacts();
  const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(bridge.base + 'reply', {method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
      body:JSON.stringify({id:request.id,kind:'help',nodeId:n.id,question:n.question,baseRevision:session.revision})});
    if (!response.ok) throw Error((await response.json()).error || 'Could not request help.');
    await refresh();
  } catch (error) {
    request.error = error.name === 'AbortError' ? 'Delivery is unconfirmed. Check your agent chat or copy the request.' : error.message;
  } finally {
    clearTimeout(timeout); request.busy=false;
    renderQuestionHelp(n); renderArtifacts();
  }
}

function questionHelpWindowId(nodeId, mode) { return 'question-help:' + nodeId + ':' + mode; }
function questionHelpWindowFiles() {
  if (innerWidth < 1000) return [];
  return session.nodes.flatMap(n => ['simple','walk'].map(mode => ({
    id:questionHelpWindowId(n.id, mode), kind:'help', nodeId:n.id, mode, derived:true,
    title:n.id + ' · ' + (mode === 'simple' ? 'Wait, what?' : 'Walk me through it')
  })));
}
function openQuestionHelpWindow(n, mode) {
  const id = questionHelpWindowId(n.id, mode);
  if (maximizedArtifactId && maximizedArtifactId !== id) restoreMaximizedArtifact();
  questionHelpView(n).mode = mode;
  let view = artifactViews[id];
  if (!view || !artifactVisible(view)) {
    const {w,h} = available(), width = Math.min(mode === 'walk' ? 620 : 510, w - 32), height = Math.min(mode === 'simple' ? 760 : 660, h - 48);
    const offset = mode === 'walk' ? 36 : 0;
    view = artifactViews[id] = {...newArtifactView(), x:(16 + Math.min(offset, Math.max(0,w-width-32)) - pan.x)/pan.scale,
      y:(20 + Math.min(offset,Math.max(0,h-height-40)) - pan.y)/pan.scale, width:width/pan.scale, height:height/pan.scale, zoom:documentZoom(Math.round(4/pan.scale)/4)};
  }
  view.minimized = false;
  renderArtifacts();
  const element = artifactWindows.get(id);
  element.style.zIndex = ++artifactOrder;
  element.querySelector('.artifact-drag').focus({preventScroll:true});
  saveArtifactViews();
  if (!currentQuestionHelp(n) && !pendingQuestionHelp(n) && !questionHelpRequests.get(n.id)?.busy && bridge && connected) requestQuestionHelp(n);
}
function closeQuestionHelpWindow(nodeId, mode) {
  const id = questionHelpWindowId(nodeId, mode);
  if (maximizedArtifactId === id) restoreMaximizedArtifact();
  delete artifactViews[id];
  if (questionHelpViews.get(nodeId)?.mode === mode) questionHelpViews.get(nodeId).mode=null;
  renderArtifacts(); saveArtifactViews();
  if (selected === nodeId) document.getElementById(mode === 'simple' ? 'helpSimple' : 'helpWalk')?.focus({preventScroll:true});
  else document.getElementById('presence').focus({preventScroll:true});
}
function renderQuestionHelpWindow(file, element) {
  const n = get(file.nodeId), view = questionHelpView(n);
  element.classList.add('help-window');
  element.onkeydown = event => {
    if (event.key !== 'Escape') return;
    event.preventDefault(); event.stopPropagation();
    if (maximizedArtifactId === file.id) restoreMaximizedArtifact();
    else closeQuestionHelpWindow(file.nodeId, file.mode);
  };
  const maximize = element.querySelector('.artifact-maximize');
  maximize.setAttribute('aria-label', maximizedArtifactId === file.id ? 'Restore window size' : 'Maximize help window');
  maximize.title = maximizedArtifactId === file.id ? 'Restore window size (Esc)' : 'Maximize help window';
  element.querySelector('.artifact-close').title = 'Close help window';
  element.querySelector('.artifact-minimize').title = artifactViews[file.id].minimized ? 'Restore help window' : 'Minimize to title bar';
  element.querySelector('.artifact-body').setAttribute('aria-label', 'Question help');
  element.querySelector('.document-zoom').setAttribute('aria-label', 'Help zoom');
  element.querySelector('.artifact-close').setAttribute('aria-label', 'Close ' + file.title);
  element.querySelector('.contents-toggle').hidden = true;
  element.querySelector('.artifact-toc').hidden = true;
  element.querySelector('.artifact-body').onscroll = () => updateHelpScroll(element);
  element.querySelector('.artifact-status').title = '';
  element.querySelector('.artifact-body').dataset.mode = 'rendered';
  const body = element.querySelector('.artifact-document');
  body.id = file.id + '-content';
  const signature = JSON.stringify([n, currentQuestionHelp(n), pendingQuestionHelp(n), questionHelpRequests.get(n.id), view.level, view.step, connected, listening]);
  if (element.helpSignature !== signature) {
    element.helpSignature = signature;
    renderQuestionHelp(n, body, file.mode);
  }
  updateHelpScroll(element);
}
function updateHelpScroll(element) {
  const body = element.querySelector('.artifact-body');
  const more = body.scrollHeight - body.clientHeight - body.scrollTop > 8;
  element.querySelector('.artifact-status').textContent = more ? 'Scroll for more ↓' : 'Question help';
}
