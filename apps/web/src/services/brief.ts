// The teacher's brief (activity.json) as the form edits it. A new option needs its type, its default value, how it is read
// and, when it belongs to one kind of document only, where it is dropped: everything is here.
import { t } from '../i18n'

export const PRINT_FONTS = ['normal', 'cursive', 'dyslexia'] as const
type PrintFont = typeof PRINT_FONTS[number]
// Exercise types of a printable worksheet (same ids as the API's FICHA_EXERCISES).
export const EXERCISE_TYPES = ['choice', 'true_false', 'gap', 'order', 'match', 'classify', 'open', 'calc'] as const
type ExerciseType = typeof EXERCISE_TYPES[number]
// Calculation worksheet («calculo» template): the API generates the operations from these settings.
export const CALC_OPS = ['add', 'sub', 'mul', 'div', 'mixed'] as const
type CalcOp = typeof CALC_OPS[number]
export const CALC_FORMATS = ['line', 'column'] as const
type CalcFormat = typeof CALC_FORMATS[number]
export const CALC_CARRIES = ['any', 'with', 'without'] as const
type CalcCarry = typeof CALC_CARRIES[number]

export type Activity = { kind: 'actividad' | 'situacion' | 'ficha'; title: string; instructions: string; language: string; level: string;
  activity_type: string; accessibility: { large_text: boolean; high_contrast: boolean; font: PrintFont }; answer_key: boolean
  exercise_types: ExerciseType[]; exercise_count: number | null; levels: 1 | 3; reading: boolean
  calc_ops: CalcOp[]; calc_digits: number; calc_count: number; calc_problems: number
  calc_format: CalcFormat; calc_carry: CalcCarry; calc_remainder: boolean; calc_multiplier: 1 | 2
  area: string; course: string; sessions: number; context: string; challenge: string; final_product: string;
  evaluation: string; diversity: string }
export type StoredBrief = Record<string, unknown>

const record = (value: unknown): StoredBrief => typeof value === 'object' && value !== null ? value as StoredBrief : {}
const text = (value: unknown, otherwise = '') => typeof value === 'string' ? value : otherwise
const number = (value: unknown, otherwise: number) => typeof value === 'number' ? value : otherwise
const known = <T>(values: readonly T[], list: unknown): T[] =>
  Array.isArray(list) ? list.filter((item): item is T => (values as readonly unknown[]).includes(item)) : []

export function parseBrief(content: string): StoredBrief {
  const parsed: unknown = content.trim() ? JSON.parse(content) : {}
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) throw new Error(t('invalidActivity'))
  return parsed as StoredBrief
}

// What the form shows: a missing or unknown value becomes the usual one.
export function activityFrom(source: StoredBrief): Activity {
  const accessibility = record(source.accessibility)
  const operations = known(CALC_OPS, source.calc_ops)
  return {
    kind: source.kind === 'situacion' || source.kind === 'ficha' ? source.kind : 'actividad',
    title: text(source.title),
    instructions: text(source.instructions),
    language: text(source.language, 'es'),
    level: text(source.level, 'primaria'),
    activity_type: text(source.activity_type, 'cuestionario'),
    accessibility: { large_text: accessibility.large_text === true, high_contrast: accessibility.high_contrast === true,
      font: PRINT_FONTS.includes(accessibility.font as PrintFont) ? accessibility.font as PrintFont : 'normal' },
    answer_key: source.answer_key === true,
    exercise_types: known(EXERCISE_TYPES, source.exercise_types),
    exercise_count: typeof source.exercise_count === 'number' ? source.exercise_count : null,
    levels: source.levels === 3 ? 3 : 1,
    reading: source.reading === true,
    calc_ops: operations.length ? operations : ['add', 'sub'],
    calc_digits: number(source.calc_digits, 2),
    calc_count: number(source.calc_count, 12),
    calc_problems: number(source.calc_problems, 3),
    calc_format: source.calc_format === 'column' ? 'column' : 'line',
    calc_carry: CALC_CARRIES.includes(source.calc_carry as CalcCarry) ? source.calc_carry as CalcCarry : 'any',
    calc_remainder: source.calc_remainder === true,
    calc_multiplier: source.calc_multiplier === 2 ? 2 : 1,
    area: text(source.area),
    course: text(source.course),
    sessions: number(source.sessions, 4),
    context: text(source.context),
    challenge: text(source.challenge),
    final_product: text(source.final_product),
    evaluation: text(source.evaluation),
    diversity: text(source.diversity),
  }
}

export const isCalcBrief = (stored: StoredBrief) => stored.template === 'calculo'

// What is saved: the form over what the file already had, without the options of other kinds of document.
export function briefToStore(original: StoredBrief, activity: Activity): StoredBrief {
  const saved: StoredBrief = { ...original, ...activity,
    accessibility: { ...record(original.accessibility), ...activity.accessibility },
    // An emptied number input gives '': store «let the AI decide» as null.
    exercise_count: Number.isInteger(activity.exercise_count) ? activity.exercise_count : null,
  }
  const calc = isCalcBrief(original), worksheet = activity.kind === 'ficha'
  // Calculation settings only belong to calculation worksheets; the worksheet fields not to interactive activities.
  if (!calc) for (const key of ['calc_ops', 'calc_digits', 'calc_count', 'calc_problems', 'calc_format', 'calc_carry', 'calc_remainder', 'calc_multiplier']) delete saved[key]
  if (!worksheet) for (const key of ['answer_key', 'exercise_types', 'exercise_count']) delete saved[key]
  if (!worksheet || calc || activity.levels !== 3) delete saved.levels
  if (!worksheet || calc || !activity.reading) delete saved.reading
  return saved
}

// The settings that change the operations: only then the API has to make them again.
export const calcKey = (value: Activity) => JSON.stringify([value.calc_ops, value.calc_digits, value.calc_count,
  value.calc_format, value.calc_carry, value.calc_remainder, value.calc_multiplier])
