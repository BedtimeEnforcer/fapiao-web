/* 原件操作仅在最终确认后提交。发票库预览始终使用备份。 */
const originalLabels = {
  ready: '原件正常', found: '已找到', missing: '未找到', changed: '内容不符',
  choose: '待选择', unlinked: '待关联', backup: '备份异常', lost: '均不可用',
  unavailable: '无法访问', untracked: '未入库',
};

async function originalRequest(route, payload) {
  const { data } = await api('/api/' + route, { method: 'POST', body: JSON.stringify(payload) });
  if (!data.ok) throw new Error(data.error || '暂时无法检查原件');
  return data;
}

async function refreshOriginalTags() {
  const buttons = [...el.vaultBody.querySelectorAll('.orig-tag')];
  if (!buttons.length) return;
  try {
    const { rows } = await originalRequest('vault/originals', { ids: buttons.map(b => +b.dataset.id) });
    buttons.forEach((b, i) => {
      const item = rows[i];
      b.dataset.state = item.state;
      b.textContent = originalLabels[item.state];
      b.title = item.path || (item.state === 'unlinked' ? '发票库已有副本，原地改名时需先找到原件' : '查看原件状态');
    });
  } catch {
    buttons.forEach(b => { b.textContent = '重新检查'; });
  }
}

function openOriginals(payload, proceed, copyInstead) {
  const dialog = document.createElement('dialog');
  dialog.className = 'originals';
  dialog.setAttribute('aria-labelledby', 'origTitle');
  dialog.innerHTML = `<h3 id="origTitle">${proceed ? '确认原地重命名' : '原件位置'}</h3>
    <p aria-live="polite">正在比对原件与库内备份…</p><section></section>
    <output role="status"></output><footer><button class="btn" data-op="close">${proceed ? '取消' : '关闭'}</button>
    <button class="btn" data-op="copy" hidden>全部复制后改名</button>
    <button class="btn btn-primary" data-op="run" hidden></button></footer>`;
  document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove(), { once: true });
  dialog.showModal();
  const list = dialog.querySelector('section');
  const run = dialog.querySelector('[data-op=run]');
  const note = dialog.querySelector('output');
  const ready = r => ['ready', 'found'].includes(r.state);
  let rows = [];
  const button = (op, label) => `<button class="btn" data-op="${op}">${label}</button>`;
  const options = paths => paths.map((path, i) =>
    `<button data-op="bind" data-index="${i}">关联到 ${esc(path)}</button>`).join('');

  async function refresh() {
    run.hidden = true;
    const data = await originalRequest(proceed ? 'pool/originals' : 'vault/originals', payload);
    rows = data.rows.sort((a, b) => Number(ready(a)) - Number(ready(b)));
    const count = rows.filter(ready).length;
    const skipped = rows.length - count;
    dialog.querySelector('p').innerHTML = proceed
      ? `<strong>可改名 ${count} 张</strong>　<span class="orig-count">需处理 ${skipped} 张</span><br>只更改原件文件名，保留库内备份。`
        + (skipped ? '未解决的发票将跳过本次所有操作，包括合并。' : '')
      : '重新关联只更新原件位置，库内备份保持不变。';
    list.innerHTML = rows.map((r, i) => {
      const usable = !['untracked', 'backup', 'lost', 'unavailable'].includes(r.state);
      const info = {
        found: '在原目录找到一份内容相同的文件。',
        changed: '原路径的文件内容不同，不会修改或覆盖。',
        unlinked: '没有本地原件路径。可选择文件夹查找，或另存备份。',
        lost: '原件与备份均不可用，请找回文件后重新导入。',
        backup: '无法核验备份，请保留原件并检查发票库。',
        choose: '请确认要使用的原件。',
        missing: '可能已移动或删除。查找仅检查所选文件夹这一层。',
      }[r.state];
      const group = !proceed ? '' : i === 0 && skipped ? `<h4>需处理 · ${skipped}</h4>`
        : i === skipped ? `<h4>可改名 · ${count}</h4>` : '';
      return `${group}<article data-row="${i}" data-state="${esc(r.state)}"><header><b>${esc(r.filename || r.name || '发票')}</b>
        <span class="orig-tag" data-state="${r.state}">${originalLabels[r.state]}</span></header>
        ${r.path ? `<div class="orig-path" title="${esc(r.path)}">${esc(r.path)}</div>` : ''}
        ${info ? `<div class="orig-reason">${info}</div>` : ''}
        <aside>${options(r.candidates || [])}</aside>
        ${r.state === 'found' ? button('accept', '记住新位置') : ''}
        ${usable && (!proceed || !ready(r)) ? button('search', '在文件夹中查找') : ''}
        ${r.state === 'missing' && r.restore_here ? button('restore', '恢复到原位置') : ''}
        ${usable && !ready(r) ? button('save', '恢复到其他目录') : ''}</article>`;
    }).join('');
    run.textContent = skipped ? `仅处理可用的 ${count} 张` : `确认改名 · ${count} 张`;
    run.hidden = !proceed || !count;
    dialog.querySelector('[data-op=copy]').hidden = !copyInstead || !skipped;
  }

  dialog.onclick = async e => {
    const b = e.target.closest('[data-op]');
    if (!b || dialog.getAttribute('aria-busy') === 'true') return;
    const op = b.dataset.op;
    if (op === 'close') return dialog.close();
    if (op === 'copy' && copyInstead) { dialog.close(); return copyInstead(); }
    if (op === 'run') {
      dialog.close();
      return proceed(Object.fromEntries(rows.filter(ready).map(r => [r.row_id, r.path])));
    }
    dialog.setAttribute('aria-busy', 'true');
    note.textContent = '';
    try {
      const article = b.closest('article');
      const r = rows[article.dataset.row];
      let folder = '';
      if (op === 'search' || op === 'save') {
        const { data } = await api(API.pickdir, { method: 'POST', body: '{}' });
        if (!dialog.open || !data.dir) return;
        folder = data.dir;
      }
      if (op === 'search') {
        const result = await originalRequest('vault/originals', { ids: [r.id], folder });
        const matches = result.rows[0].candidates;
        if (!matches?.length) {
          note.textContent = '未找到内容相同的文件，请尝试其他文件夹。';
          return;
        }
        r.candidates = matches;
        article.querySelector('aside').innerHTML = options(matches);
        return;
      }
      const bind = op === 'bind' || op === 'accept';
      const path = op === 'bind' ? r.candidates[b.dataset.index] : r.path;
      if (!confirm(bind ? `将此文件登记为原件？\n${path}`
        : `从库内备份恢复文件？不会覆盖已有文件。\n${folder || path}`)) return;
      const result = await originalRequest('vault/original', {
        id: r.id, action: bind ? 'bind' : 'restore', path, folder,
      });
      note.textContent = (bind ? '已关联 ' : '已恢复 ') + result.path;
      if (!proceed) {
        vault.workbenchDirty = wb.sourcePaths.size > 0;
        await vaultFetchList();
      }
      await refresh();
    } catch (err) {
      note.textContent = err.message;
    } finally {
      dialog.removeAttribute('aria-busy');
    }
  };
  refresh().catch(err => { dialog.querySelector('p').textContent = err.message; });
}
