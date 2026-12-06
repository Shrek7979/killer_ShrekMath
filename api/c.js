// 회원 전용 문항 파일
//  GET /p/<경로>  →  vercel.json 이 /api/c?f=<경로> 로 넘긴다.
//  · 샘플 문항은 site/ 에 공개로 두고, 나머지는 build.py 가 paid/ 에 만든다(site/ 밖이라 직접 받을 수 없다).
const path = require('path');
module.exports = require('./_member')(path.join(process.cwd(), 'paid'));
