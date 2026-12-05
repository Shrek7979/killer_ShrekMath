// 회원 전용 문항 파일 (Vercel 서버리스 함수 + Neon Postgres)
//  GET /p/<경로>  →  vercel.json 이 /api/c?f=<경로> 로 넘긴다.
//  · 샘플 문항은 site/ 에 공개로 두고, 나머지는 build.py 가 paid/ 에 만든다(site/ 밖이라 직접 받을 수 없다).
//  · 로그인할 때 api/auth.js 가 내려 준 쿠키(km_s)의 토큰이 살아 있는 세션이면 파일을 보내 주고, 아니면 401.
const { neon } = require('@neondatabase/serverless');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const SESSION_DAYS = 180;
const ROOT = path.join(process.cwd(), 'paid');
const TYPES = { json: 'application/json; charset=utf-8', webp: 'image/webp', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', svg: 'image/svg+xml', gif: 'image/gif' };
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const cookieTok = req => {
  const m = String(req.headers.cookie || '').match(/(?:^|;\s*)km_s=([0-9a-f]{64})(?:;|$)/);
  return m ? m[1] : '';
};

module.exports = async (req, res) => {
  const deny = (code, msg) => { res.setHeader('Cache-Control', 'no-store'); res.status(code).json({ error: msg }); };
  if (req.method !== 'GET' && req.method !== 'HEAD') return deny(405, 'GET only');
  let f = String((req.query && req.query.f) || '');
  if (Array.isArray(req.query && req.query.f)) f = req.query.f.join('/');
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
    console.error('c:', e && e.message);
    return deny(502, 'account store error');
  }

  const full = path.join(ROOT, f);
  if (!full.startsWith(ROOT + path.sep)) return deny(400, 'bad path');
  let buf;
  try { buf = fs.readFileSync(full); } catch (e) { return deny(404, 'not found'); }
  res.setHeader('Content-Type', TYPES[ext]);
  res.setHeader('Cache-Control', 'private, max-age=3600');   // 회원 본인 브라우저에만 저장
  res.setHeader('Vary', 'Cookie');
  res.status(200).send(buf);
};
