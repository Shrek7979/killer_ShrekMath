// 회원 전용 파일 보내기 공통 코드 (api/c.js · api/ea.js · api/eb.js)
//  · 로그인할 때 api/auth.js 가 내려 준 쿠키(km_s)의 토큰이 살아 있는 세션이면 파일을 보내 주고, 아니면 401.
//  · 파일 이름이 _ 로 시작하므로 Vercel 은 이 파일을 함수로 만들지 않는다.
const { neon } = require('@neondatabase/serverless');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const SESSION_DAYS = 180;
const TYPES = { json: 'application/json; charset=utf-8', webp: 'image/webp', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', svg: 'image/svg+xml', gif: 'image/gif' };
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const cookieTok = req => {
  const m = String(req.headers.cookie || '').match(/(?:^|;\s*)km_s=([0-9a-f]{64})(?:;|$)/);
  return m ? m[1] : '';
};

// ROOT: 보낼 파일이 있는 폴더의 절대 경로 — 각 함수 파일에서 path.join(process.cwd(), '…') 로 넘긴다(vercel.json includeFiles 와 같은 폴더).
module.exports = ROOT => async (req, res) => {
  const deny = (code, msg) => { res.setHeader('Cache-Control', 'no-store'); res.status(code).json({ error: msg }); };
  if (req.method !== 'GET' && req.method !== 'HEAD') return deny(405, 'GET only');
  let f = (req.query && req.query.f) || '';
  if (Array.isArray(f)) f = f.join('/');
  f = String(f);
  try { f = decodeURIComponent(f); } catch (e) { return deny(400, 'bad path'); }
  if (!f || f.length > 300 || f.includes('..') || f.startsWith('/') || !/^[\w\-./가-힣ㄱ-ㅎ() ,·]+$/.test(f)) return deny(400, 'bad path');
  const ext = (f.split('.').pop() || '').toLowerCase();
  if (!TYPES[ext]) return deny(400, 'bad type');

  const tok = cookieTok(req);
  if (!tok) return deny(401, 'members only');
  const dbUrl = process.env.DATABASE_URL || process.env.POSTGRES_URL;
  if (!dbUrl) return deny(503, 'account store not connected');
  try {
    const sql = neon(dbUrl);
    const r = await sql`SELECT 1 FROM km_session WHERE tok = ${sha(tok)} AND created_at > now() - make_interval(days => ${SESSION_DAYS})`;
    if (!r.length) return deny(401, 'members only');
  } catch (e) {
    console.error('member:', e && e.message);
    return deny(502, 'account store error');
  }

  const full = path.join(ROOT, f);
  if (!full.startsWith(ROOT + path.sep)) return deny(400, 'bad path');
  let buf;
  try { buf = fs.readFileSync(full); } catch (e) { return deny(404, 'not found'); }
  res.setHeader('Content-Type', TYPES[ext]);
  res.setHeader('Cache-Control', 'private, max-age=86400');   // 회원 본인 브라우저에만 저장
  res.setHeader('Vary', 'Cookie');
  res.status(200).send(buf);
};
