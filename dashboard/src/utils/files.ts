export interface FileRule { exts: string[]; maxMB: number }
export const AUDIO_RULE: FileRule = { exts: [], maxMB: 200 }
export const DOC_RULE: FileRule = { exts: ['pdf', 'docx', 'txt', 'md'], maxMB: 50 }

/** Returns an error message, or null when the file is acceptable. */
export function validateFile(f: File, rule: FileRule): string | null {
  const ext = f.name.split('.').pop()?.toLowerCase() ?? ''
  if (rule.exts.length > 0 && !rule.exts.includes(ext)) return `Unsupported type ".${ext}". Allowed: ${rule.exts.map(e => e.toUpperCase()).join(', ')}.`
  if (f.size === 0) return 'File is empty.'
  if (f.size > rule.maxMB * 1048576) return `File is larger than ${rule.maxMB} MB.`
  return null
}
