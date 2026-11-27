export type Example = {
  badge: string;
  title: string;
  problem: string[];
  steps: string[];
  answer: string;
};

export type Point = {
  title: string;
  body: string;
};

export const CONCEPTS: Point[] = [
  {
    title: '整数であることを使う',
    body: 'x, y が整数だと値は飛び飛びになる。範囲を絞れば有限個に調べられることが多い。',
  },
  {
    title: '割り切れを式で表す',
    body: 'a が b で割り切れる ⇔ a = bk（k は整数）。まず式にするのが出発点になる。',
  },
  {
    title: '余りで分類する',
    body: '2 や 3 で割った余りで場合分けし、各場合の性質を調べる。',
  },
  {
    title: '積の形にする',
    body: '因数分解して、積の形から整数であるための条件を読み取る。',
  },
];

export const EXAMPLES: Example[] = [
  {
    badge: '例題 1',
    title: '連続する整数と倍数',
    problem: [
      'n を自然数とするとき、',
      'n³ − n は 6 の倍数であることを示せ。',
    ],
    steps: [
      'n³ − n = (n − 1)·n·(n + 1)',
      '連続する3つの整数の中には偶数が必ずあるので、2 の倍数',
      '連続する3つの整数の中には 3 の倍数が必ずあるので、3 の倍数',
      '2 と 3 は互いに素なので、2 の倍数かつ 3 の倍数は 6 の倍数',
    ],
    answer: 'n³ − n は 6 の倍数（証明終わり）',
  },
  {
    badge: '例題 2',
    title: '累乗の余り',
    problem: ['2¹⁰⁰ を 7 で割った余りを求めよ。'],
    steps: [
      '2³ = 8 は 7 で割ると 1 余る',
      '100 = 3 × 33 + 1 より 2¹⁰⁰ = (2³)³³ × 2',
      '(2³)³³ を 7 で割った余りは 1 なので、2¹⁰⁰ を 7 で割った余りは 2',
    ],
    answer: '2',
  },
  {
    badge: '例題 3',
    title: '不定方程式の整数解',
    problem: [
      '3x + 5y = 52 を満たす正の整数の組 (x, y) を',
      'すべて求めよ。',
    ],
    steps: [
      '3x ≡ 0 より、5y ≡ 52 ≡ 1 (mod 3)',
      '5 ≡ 2 より 2y ≡ 1 (mod 3)。よって y ≡ 2 (mod 3)',
      'x ≥ 1 より 5y ≤ 49。y ≥ 1 と合わせて y = 2, 5, 8',
      'y = 2, 5, 8 のとき、x = 14, 9, 4',
    ],
    answer: '(x, y) = (14, 2), (9, 5), (4, 8)',
  },
];

export const SUMMARY: Point[] = [
  {
    title: '割り切れの証明',
    body: '連続する整数や因数分解に着目する（例題1）',
  },
  {
    title: '余りの計算',
    body: '累乗の余りの周期を見つける（例題2）',
  },
  {
    title: '不定方程式',
    body: '3 で割った余りで条件を絞り、範囲を押さえて全部調べる（例題3）',
  },
];
