// Checks the ranking logic inside index.html without a browser: node tests/site_check.js
const fs = require('fs'), path = require('path'), assert = require('assert');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
let src = html.match(/<script>\r?\n([\s\S]*?)<\/script>/)[1];
src = src.slice(0, src.indexOf('async function init(){'));
const el = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => '' : el(), set: () => true, apply: () => el() });
const mem = {}, env = { localStorage: { getItem: k => mem[k] ?? null, setItem: (k, v) => mem[k] = v }, location: { hash: '', pathname: '/' }, history: { replaceState() {} },
  document: { querySelector: el, querySelectorAll: () => [], createElement: el, addEventListener() {}, body: el(), documentElement: el(), activeElement: null }, addEventListener() {} };
const api = new Function(...Object.keys(env), src + ';return{st,KINDS,km,GEO,run:r=>{rawJobs=r;rebuild();return Object.fromEntries(jobs.map(j=>[j.title,j]))}}')(...Object.values(env));

const kind = t => api.KINDS.find(([, re]) => re.test(t))[0];
for (const [title, want] of [['BI Developer', 'BI'], ['Senior Data Engineer', 'מהנדס דאטה / ETL'], ['Software & Data Engineer', 'מהנדס דאטה / ETL'], ['מפתח/ת ETL', 'מהנדס דאטה / ETL'], ['DBA ORACLE', 'DBA'],
  ['Data Scientist', 'Data Science'], ['Software Engineer (Data Platform)', 'תוכנה בתשתיות דאטה'], ['Product Analyst', 'אנליסט'], ['Senior System Analyst', 'מנתח מערכות'], ['BI Project Manager', 'ניהול פרויקטי דאטה'], ['Head of Data', 'דאטה כללי וניהול']])
  assert.equal(kind(title), want, title);
assert(Object.values(api.GEO).every(p => p[0] > 29 && p[0] < 34 && p[1] > 34 && p[1] < 36));
assert(api.km('תל אביב', 'חיפה') > 75 && api.km('תל אביב', 'חיפה') < 90);

Object.assign(api.st.profile, { skills: ['SQL', 'Power BI'], roles: ['דאטה'], kinds: ['BI', 'מהנדס דאטה / ETL'], yoeMin: 3, yoeMax: 7, home: 'חיפה', noTemp: true });
const job = (title, skills, requirements, location, i) => ({ company: 'c' + i, title, url: 'https://x.com/' + i, skills, requirements, location, min_yoe: 4, discovered_at: new Date().toISOString() });
const J = api.run([
  job('BI Developer', ['SQL', 'Power BI', 'Python'], 'SQL and Power BI\nPython - an advantage', 'Haifa, Israel', 1), job('Data Engineer', ['Python', 'AWS', 'SQL'], 'Python, AWS and SQL', 'Tel Aviv, Israel', 2),
  job('Data Scientist', ['SQL'], 'SQL', 'Haifa, Israel', 3), job('BI Analyst (Temporary)', ['SQL'], 'SQL', 'Haifa, Israel', 4)]);
assert.deepEqual(J['BI Developer'].miss, []);  // an advantage is not a gap
assert.deepEqual(J['Data Engineer'].miss, ['Python', 'AWS']);
assert(J['BI Developer'].score > J['Data Engineer'].score + 20 && J['BI Developer'].score <= 100);
assert(J['Data Scientist'].noise && J['BI Analyst (Temporary)'].noise && !J['Data Engineer'].noise);
const K = api.run([job('BI Developer', ['SQL', 'Informatica'], 'SQL\nיתרון משמעותי\nInformatica\nהגשת מועמדות:\nטלפון', 'Haifa, Israel', 1)])['BI Developer'];
assert.deepEqual([K.miss, K.requirements.split('\n').length], [[], 3]);  // below an "advantage" heading; the form is cut
console.log('site: OK');
