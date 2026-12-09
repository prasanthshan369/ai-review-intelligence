export const reviewIntelligenceKeys = {
  latest: ['review-intelligence', 'latest'] as const,
  job: (id: string) => ['review-intelligence', 'job', id] as const,
  results: (id: string) => ['review-intelligence', 'results', id] as const,
}

export const responseKeys = {
  all: ['response'] as const,
  job: (id: string) => ['response', 'job', id] as const,
  upload: (id: string) => ['response', 'upload', id] as const,
  list: (jobId: string | null) => ['response', 'list', jobId ?? 'all'] as const,
  history: (id: string) => ['response', 'history', id] as const,
}

export const brandKeys = {
  all: (brand: string) => ['brands', brand.trim()] as const,
  attributes: (brand: string, category?: string) => {
    const cleanBrand = brand.trim()
    const cleanCategory = category?.trim()
    return cleanCategory
      ? (['brands', cleanBrand, 'attributes', cleanCategory] as const)
      : (['brands', cleanBrand, 'attributes'] as const)
  },
}
