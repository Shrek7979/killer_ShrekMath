// 회원 전용 논술 문제은행 이미지 (2024학년도 이후)
//  GET /x/jb-2024-….webp → vercel.json 이 /api/eb?f=… 로 넘긴다.
const path = require('path');
module.exports = require('./_member')(path.join(process.cwd(), 'essx/b'));
