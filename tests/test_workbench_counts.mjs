// 仅执行纯筛选与渲染逻辑。全量数据、筛选结果和切换状态后的计数必须一致。
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const el = { wbChips: {}, wbKpis: {} };
const ctx = vm.createContext({ el, esc: String, fmtMoney: String });
for (const name of ['journey', 'workbench', 'vault']) {
  vm.runInContext(readFileSync(new URL('../web/js/' + name + '.js', import.meta.url), 'utf8'), ctx);
}
const run = code => vm.runInContext(code, ctx);
run(`
  wb.cats = new Set(['other']);
  wb.rows = Array.from({length:23}, (_,i) => ({
    kind:'vat', type:i<18?'快递费':'发票', mid:i<4?'办公用品':'',
    check:{status:i<2?'review':'pass'}, path:'sample-'+i,
  }));
  wbRenderChips();
`);
assert.match(el.wbChips.innerHTML, /data-mid="all">全部<span class="cn">23</);
for (const [group, count] of [['办公用品',4], ['快递费',14], ['未分类',5], ['all',23]]) {
  assert.equal(run(`wb.mid='${group}';wbVisible().length`), count);
}
run("wb.status='issues';wbRenderKpis(wbVisible())");
assert.equal(run('wbVisible().length'), 2);
assert.match(el.wbKpis.innerHTML, /返回全部/);
run(`
  wb.cats.clear();
  wb.rows = Array.from({length:61}, (_,i) => ({
    kind:'hotel', completeness:i<47?'complete':'missing', path:'sample-'+i
  }));
  wb.status='complete';
  wbRenderKpis(wbVisible());
`);
assert.equal(run('wbVisible().length'), 47);
assert.match(el.wbKpis.innerHTML, /行程待补<\/span><span class="kpi-value">14</);
run("wb.status='missing'; wbRenderKpis(wbVisible())");
assert.equal(run('wbVisible().length'), 14);
assert.match(el.wbKpis.innerHTML, /行程完整<\/span><span class="kpi-value">47</);
run("wb.rows.forEach(r=>r.completeness='complete');wb.status='all';wbRenderKpis(wbVisible())");
assert.match(el.wbKpis.innerHTML, /data-status="missing"[^>]* disabled>/);
assert.equal(run("wb.status='missing'; wbVisible().length"), 0);
assert.equal(run("vaultKindName('vat')"), '其他发票');
assert.equal(run("vaultKindKeys({noninvoice:5,vat:6,hotel:3,custom:2}).at(-1)"), 'noninvoice');
console.log('票种分组、状态切换、行程更新和发票库排序回归通过');
