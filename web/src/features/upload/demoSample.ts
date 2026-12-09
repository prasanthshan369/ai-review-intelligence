import { downloadResponseTemplate } from '@/shared/api/responses'

const XLSX_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

/** Fetch the shared backend sample workbook as a File so it goes through the normal upload flow. */
export async function loadDemoWorkbook(): Promise<File> {
  const { blob, filename } = await downloadResponseTemplate()
  return new File([blob], filename, { type: XLSX_TYPE })
}
