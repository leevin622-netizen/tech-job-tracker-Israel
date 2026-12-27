// Checks the ranking logic inside index.html without a browser: node tests/site_check.js
const fs = require('fs'), path = require('path'), assert = require('assert');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
let src = html.match(/<script>\r?\n([\s\S]*?)<\/script>/)[1];
src = src.slice(0, src.indexOf('/* ---------- SHELL'));
const el = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => '' : el(), set: () => true, apply: () => el() });
const mem = {}, env = { localStorage: { getItem: k => mem[k] ?? null, setItem: (k, v) => mem[k] = v }, location: { hash: '', pathname: '/' }, history: { replaceState() {} },
  document: { querySelector: el, querySelectorAll: () => [], createElement: el, addEventListener() {}, body: el(), documentElement: el(), activeElement: null }, addEventListener() {} };
const api = new Function(...Object.keys(env), src + ';return{st,KINDS,isData,cvReport,setCv:t=>{cv=t},inCv,syncData,km,GEO,run:r=>{rawJobs=r;rebuild();return Object.fromEntries(jobs.map(j=>[j.title,j]))}}')(...Object.values(env));

const kind = t => api.KINDS.find(([, re]) => re.test(t))[0];
for (const [title, want] of [['BI Developer', 'BI'], ['Senior Data Engineer', 'מהנדס דאטה / ETL'], ['Software & Data Engineer', 'מהנדס דאטה / ETL'], ['מפתח/ת ETL', 'מהנדס דאטה / ETL'], ['DBA ORACLE', 'DBA'],
  ['Data Scientist', 'Data Science'], ['Software Engineer (Data Platform)', 'תוכנה בתשתיות דאטה'], ['Product Analyst', 'אנליסט'], ['Senior System Analyst', 'מנתח מערכות'], ['מנתח/ת מערכות', 'מנתח מערכות'], ['BI Project Manager', 'ניהול פרויקטי דאטה'], ['Head of Data', 'דאטה כללי וניהול']])
  assert.equal(kind(title), want, title);
for (const [title, want] of [['מנתח/ת מערכות- אינטגרציה', true], ['Commission Analyst', true], ['Cyber Security Analyst', false], ['NOC Analyst', false], ['מנתח/ת מערכות סייבר', false]])
  assert.equal(api.isData(title), want, title);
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
const py = (skills, req) => { api.st.profile.skills = skills; const r = api.run([job('BI Developer', ['SQL', 'Python'], req, 'Haifa, Israel', 1)])['BI Developer']; return [r.score, r.why.includes('Python חובה')]; };
const [must, plus, none, known] = [py(['SQL'], 'SQL\nPython'), py(['SQL'], 'SQL\nPython - an advantage'), py(['SQL'], ''), py(['SQL', 'Python'], 'SQL\nPython')];
assert.deepEqual([must[1], plus[1], none[1], known[1]], [true, false, false, false]);
assert.equal(none[0] - must[0], 15);  // same tools; only a stated requirement costs points
api.st.profile.skills = ['SQL', 'Power BI'];
const K = api.run([job('BI Developer', ['SQL', 'Informatica'], 'SQL\nיתרון משמעותי\nInformatica\nהגשת מועמדות:\nטלפון', 'Haifa, Israel', 1)])['BI Developer'];
assert.deepEqual([K.miss, K.requirements.split('\n').length], [[], 3]);  // below an "advantage" heading; the form is cut
api.run([job('BI Developer', ['SQL', 'Power BI', 'Python'], 'SQL, Power BI, Python\nBuild dashboards', 'Haifa, Israel', 1), job('BI Lead', ['Python'], 'Python', 'Haifa, Israel', 2)]);
api.setCv('פיתוח דוחות בT-SQL ו-NoSQL, Javascript');
assert(api.inCv('SQL') && api.inCv('SQL Server') && !api.inCv('Java') && !api.inCv('Power BI'));  // a Hebrew prefix may touch the word
const R = api.cvReport();
assert.deepEqual([R.forget.map(x => x.k), R.learn.map(x => x.k), R.top.find(x => x.en.startsWith('Dash')).cv], [['Power BI'], ['Python'], true]);
assert(!JSON.stringify(api.syncData()).includes('Javascript'));  // the CV never reaches the gist
console.log('site: OK');
