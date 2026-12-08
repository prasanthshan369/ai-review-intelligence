/** Curated demo workbook served from web/public (10 curated fictional reviews). */
export const DEMO_WORKBOOK_URL = '/samples/sample_reviews.xlsx'
const XLSX_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

/** Fetch the bundled demo workbook as a File, so it goes through the normal upload flow. */
export async function loadDemoWorkbook(): Promise<File> {
  const response = await fetch(DEMO_WORKBOOK_URL)
  if (!response.ok) {
    throw new Error(`Sample data could not be loaded (HTTP ${response.status})`)
  }
  const blob = await response.blob()
  return new File([blob], 'sample_reviews.xlsx', { type: XLSX_TYPE })
}
