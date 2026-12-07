export const reviewIntelligenceKeys = {
  job: (id: string) => ['review-intelligence', 'job', id] as const,
  results: (id: string) => ['review-intelligence', 'results', id] as const,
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
