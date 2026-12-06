// 회원 전용 논술 문제은행 이미지 (2020~2023학년도)
//  GET /x/jb-2020-….webp → vercel.json 이 /api/ea?f=… 로 넘긴다. 함수 한 개의 크기 제한(250MB) 때문에 연도로 둘로 나눴다.
const path = require('path');
module.exports = require('./_member')(path.join(process.cwd(), 'essx/a'));
