// Interface language: English, Chinese and Japanese.
//
// Static text is marked in HTML and translated in place:
//   data-i18n="key"        sets textContent
//   data-i18n-html="key"   sets innerHTML (dictionary text only, never data)
//   data-i18n-attr="title:key;aria-label:key2"
// Dynamic text calls t('key', {name: value}), which fills {name} placeholders.
// A language switch re-translates the page and notifies onLangChange listeners,
// so pages can redraw text they built themselves.
import common from './i18n/common.js';
import room from './i18n/room.js';
import survey from './i18n/survey.js';
import signal from './i18n/signal.js';
import server from './i18n/server.js';

export const LANGS = [
  {code: 'en', label: 'EN', html: 'en'},
  {code: 'zh', label: 'ZH', html: 'zh-CN'},
  {code: 'ja', label: 'JA', html: 'ja'},
];
const STORAGE_KEY = 'lang';
const codes = LANGS.map(l => l.code);
const dictionaries = Object.fromEntries(codes.map(code =>
  [code, Object.assign({}, ...[common, room, survey, signal].map(d => d[code] ?? {}))]));

function initialLang() {
  let saved = null;
  try { saved = localStorage.getItem(STORAGE_KEY); } catch { /* storage may be blocked */ }
  if (codes.includes(saved)) return saved;
  for (const tag of navigator.languages ?? [navigator.language]) {
    const base = String(tag).toLowerCase().split('-')[0];
    if (codes.includes(base)) return base;
  }
  return 'en';
}

export let lang = initialLang();
const listeners = new Set();

const fill = (text, params) => params ? text.replace(/\{(\w+)\}/g,
  (whole, name) => name in params ? String(params[name]) : whole) : text;

export function t(key, params) {
  const text = dictionaries[lang][key] ?? dictionaries.en[key];
  if (text === undefined) {
    console.warn(`[i18n] missing key: ${key}`);
    return key;
  }
  return fill(text, params);
}

// Server messages arrive in English. Translate known ones; pass others through.
const serverTemplates = Object.entries(server).map(([english, translations]) => {
  const names = [];
  const source = english.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    .replace(/\\\{(\w+)\\\}/g, (_, name) => (names.push(name), '(.+?)'));
  return {pattern: new RegExp(`^${source}$`), names, translations};
});

export function serverText(message) {
  if (!message || lang === 'en') return message;
  for (const {pattern, names, translations} of serverTemplates) {
    const match = pattern.exec(message);
    if (match && translations[lang])
      return fill(translations[lang], Object.fromEntries(names.map((n, i) => [n, match[i + 1]])));
  }
  return message;
}

export function translatePage(root = document) {
  document.documentElement.lang = LANGS.find(l => l.code === lang).html;
  for (const el of root.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll('[data-i18n-html]')) el.innerHTML = t(el.dataset.i18nHtml);
  for (const el of root.querySelectorAll('[data-i18n-attr]')) {
    for (const pair of el.dataset.i18nAttr.split(';')) {
      const [attr, key] = pair.split(':').map(s => s.trim());
      if (attr && key) el.setAttribute(attr, t(key));
    }
  }
}

export function onLangChange(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setLang(code) {
  if (!codes.includes(code) || code === lang) return;
  lang = code;
  try { localStorage.setItem(STORAGE_KEY, code); } catch { /* keep for this page only */ }
  translatePage();
  renderSwitcher();
  for (const listener of listeners) listener(code);
}

// Top-right language menu. Hover or click opens it. After a pick the pointer
// is still inside, so the menu stays shut until the pointer re-enters the trigger.
let switcher = null;

function renderSwitcher() {
  if (!switcher) return;
  const current = LANGS.find(l => l.code === lang);
  const trigger = switcher.querySelector('.lang-trigger');
  trigger.textContent = current.label;
  trigger.setAttribute('aria-label', t('lang.label'));
  trigger.title = t('lang.label');
  for (const option of switcher.querySelectorAll('.lang-option')) {
    const active = option.dataset.lang === lang;
    option.classList.toggle('active', active);
    option.setAttribute('aria-checked', String(active));
  }
}

function mountSwitcher() {
  const host = document.querySelector('.top .tools') ?? document.querySelector('.top');
  if (!host || switcher) return;
  switcher = document.createElement('div');
  switcher.className = 'lang';
  switcher.dataset.open = 'false';
  switcher.dataset.dismissed = 'false';
  const trigger = document.createElement('button');
  trigger.type = 'button';
  trigger.className = 'lang-trigger';
  trigger.setAttribute('aria-haspopup', 'menu');
  const menu = document.createElement('div');
  menu.className = 'lang-menu';
  menu.setAttribute('role', 'menu');
  for (const {code, label} of LANGS) {
    const option = document.createElement('button');
    option.type = 'button';
    option.className = 'lang-option';
    option.dataset.lang = code;
    option.setAttribute('role', 'menuitemradio');
    option.textContent = label;
    option.addEventListener('click', () => {
      setLang(code);
      switcher.dataset.open = 'false';
      switcher.dataset.dismissed = 'true';
      trigger.setAttribute('aria-expanded', 'false');
    });
    menu.append(option);
  }
  trigger.addEventListener('pointerenter', () => { switcher.dataset.dismissed = 'false'; });
  trigger.addEventListener('click', () => {
    switcher.dataset.dismissed = 'false';
    const open = switcher.dataset.open !== 'true';
    switcher.dataset.open = String(open);
    trigger.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('pointerdown', event => {
    if (!switcher.contains(event.target)) {
      switcher.dataset.open = 'false';
      trigger.setAttribute('aria-expanded', 'false');
    }
  });
  switcher.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      switcher.dataset.open = 'false';
      trigger.setAttribute('aria-expanded', 'false');
      trigger.focus();
    }
  });
  switcher.append(trigger, menu);
  host.append(switcher);
  renderSwitcher();
}

translatePage();
mountSwitcher();
