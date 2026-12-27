import { icon } from './icons.js'
import { esc, num, plain, t } from './copy.js'
export const button = (action, body, cls = '', extra = '') =>
  `<button type="button" class="${cls}" data-do="${action}" ${extra}>${body}</button>`
export const hint = (label) => `title="${esc(label)}" aria-label="${esc(label)}"`
export const iconBtn = (action, id, label, cls = '') =>
  button(action, icon(id, 18), 'square ' + cls, hint(label))
export const option = (val, label, current) =>
  `<option value="${esc(val)}" ${val === current ? 'selected' : ''}>${esc(label)}</option>`
export const tagged = (text, style = '') => `<span class="tag ${style}">${text}</span>`
export const kv = (key, value) => `<div class="kv"><span>${key}</span><strong>${value}</strong></div>`
export const dash = '—'
export const labelModel = (id) => esc(plain(id) || t('选择模型', 'Select model'))
export const subTitle = (ico, text) => `<h2>${icon(ico, 18)}${text}</h2>`
export const note = (body, cls = '') => `<div class="note ${cls}">${body}</div>`
export const energy = (v) => v == null ? dash : num(v, 2) + ' J'
export const checks = (r) =>
  r.check == null ? t('无参考答案', 'No reference') : r.check ? t('通过', 'Passed') : t('不一致', 'Mismatch')
