import {officialDirections} from "./officialDirections.js";

export const formatNames = {onsite: 'На площадке', hybrid: 'Гибридный', remote: 'Удалённый'};

export const emptyPreferences = {
  course: '', direction: '', skills: '', interests: '', work_format: '', min_stipend_rub: '',
};
export const initialPreferences = () => ({...emptyPreferences});

const rubles = new Intl.NumberFormat('ru-RU');
const byName = new Intl.Collator('ru', {sensitivity: 'base'});
const optional = ['direction', 'skills', 'interests', 'work_format', 'min_stipend_rub'];
const normalized = text => String(text ?? '').normalize('NFC').trim().replace(/\s+/gu, ' ').toLocaleLowerCase('ru').replaceAll('ё','е');
const units = text => Array.from(text).length;

export function stipendLabel(value) {
  return value == null ? 'Оплата не указана' : value === 0 ? 'Без оплаты' : rubles.format(value) + ' ₽ / мес.';
}

function uniqueNames(parts) {
  const values = new Map();
  for (const raw of parts) {
    const name = String(raw ?? '').normalize('NFC').trim().replace(/\s+/gu, ' ');
    const key = normalized(name);
    if (key && !values.has(key)) values.set(key, name);
  }
  return [...values.values()];
}

export const splitSkills = value => uniqueNames(String(value ?? '').split(','));

export function isSelectedSkill(value, name) {
  return splitSkills(value).some(item => normalized(item) === normalized(name));
}

export function toggleSkill(value, name) {
  let selected = splitSkills(value);
  if (isSelectedSkill(value, name)) return selected.filter(s => normalized(s) !== normalized(name)).join(', ');
  return [...selected, name].join(', ');
}

// Directions are the university's official list; skill hints come from eligible catalogue conditions.
export function catalogChoices(places, course) {
  const eligible = places.filter(place => !course || (place.min_course != null && place.min_course <= Number(course)));
  return {
    directions: officialDirections,
    skills: uniqueNames(eligible.flatMap(place => String(place.skills ?? '').split(','))).sort(byName.compare),
  };
}

export function preferenceCount(values) {
  return optional.filter(key => ['skills','interests'].includes(key) ? splitSkills(values[key]).length > 0 : String(values[key] ?? '').trim() !== '').length;
}

function preferenceLabels(raw, label) {
  const values = splitSkills(raw);
  if (String(raw ?? '').trim() && !values.length) throw Error('Введите ' + label + ' или оставьте поле пустым.');
  if (values.length > 20 || values.some(value => units(value) > 80) || units(values.join(', ')) > 500) {
    throw Error('Укажите до 20 значений (' + label + '): до 80 символов каждое и до 500 символов вместе.');
  }
  return values;
}

export function profilePayload(values) {
  const course = String(values.course ?? '');
  if (course && !/^[1-6]$/.test(course)) throw Error('Выберите курс от 1 до 6.');
  const direction = String(values.direction ?? '').normalize('NFC').trim().replace(/\s+/gu,' ');
  if (units(direction) > 120) throw Error('Название направления не должно быть длиннее 120 символов.');
  const skills = preferenceLabels(values.skills, 'навыки');
  const interests = preferenceLabels(values.interests, 'интересы');
  const format = values.work_format || null;
  if (format && !Object.hasOwn(formatNames,format)) throw Error('Выберите формат из списка.');
  const pay = String(values.min_stipend_rub ?? '').trim();
  if (pay !== '' && (!/^[0-9]{1,10}$/.test(pay) || Number(pay) > 2147483647)) {
    throw Error('Укажите целую сумму от 0 до 2 147 483 647 ₽ или оставьте поле пустым.');
  }
  return {course:course ? Number(course) : null, direction, skills, interests,
    work_format:format, min_stipend_rub:pay===''?null:Number(pay)};
}

export function profileValues(profile) {
  const labelList = value => Array.isArray(value) && value.every(item=>typeof item==="string");
  if (!profile || !(profile.course===null || Number.isInteger(profile.course) && profile.course>=1 && profile.course<=6)
      || typeof profile.direction!=="string" || !labelList(profile.skills) || !labelList(profile.interests)
      || !(profile.work_format===null || Object.hasOwn(formatNames,profile.work_format))
      || !(profile.min_stipend_rub===null || Number.isInteger(profile.min_stipend_rub)
            && profile.min_stipend_rub>=0 && profile.min_stipend_rub<=2147483647)) {
    throw Error("Сервер вернул неполные данные профиля.");
  }
  return {course:profile.course===null?"":String(profile.course),direction:profile.direction,
    skills:profile.skills.join(', '),interests:profile.interests.join(', '),
    work_format:profile.work_format??"",min_stipend_rub:profile.min_stipend_rub===null?"":String(profile.min_stipend_rub)};
}

export function buildMatchQuery(values) {
  const profile = profilePayload(values);
  if (profile.course===null) throw Error('Выберите курс от 1 до 6.');
  const query = new URLSearchParams({course:String(profile.course)});
  for (const [key,value] of Object.entries(profile)) {
    if (key==="course") continue;
    if (Array.isArray(value)) {
      if(value.length) query.set(key,value.join(', '));
    } else if (value!==null && value!=="") query.set(key,String(value));
  }
  return query;
}

export function matchResponse(data) {
  if (!data || !Array.isArray(data.results) || !Number.isInteger(data.eligible_count) ||
      !Number.isInteger(data.excluded_by_course) || data.excluded_by_course < 0 ||
      data.eligible_count !== data.results.length ||
      data.results.some(row => !Number.isInteger(row?.placement?.id) || !row.placement.organization ||
        !Array.isArray(row.criteria) || row.criteria.some(criterion => !criterion || !Number.isFinite(criterion.weight) || criterion.weight <= 0 ||
          typeof criterion.key !== 'string' || typeof criterion.label !== 'string' || typeof criterion.explanation !== 'string' ||
          !['matched', 'partial', 'unmatched', 'unknown'].includes(criterion.status)) ||
        (row.score_percent !== null && (!Number.isInteger(row.score_percent) || row.score_percent < 0 || row.score_percent > 100)))) {
    throw Error('Каталог вернул неполные данные. Повторите подбор.');
  }
  return data;
}

// Saving preferences is explicit and limited to the current tab. Never store an assessment.
const templateKey = 'timpractice.match.template.v1';
export function readTemplate(storage) {
  try {
    const raw = storage.getItem(templateKey);
    if (!raw) return null;
    const candidate = JSON.parse(raw);
    if (!candidate || candidate.version !== 1 || typeof candidate.values !== 'object' || !candidate.values) return null;
    const values = initialPreferences();
    for (const key of Object.keys(values)) {
      if (key === 'interests' && candidate.values[key] === undefined) continue; // older guest templates
      if (typeof candidate.values[key] !== 'string') return null;
      values[key] = candidate.values[key];
    }
    buildMatchQuery(values);
    return values;
  } catch {
    return null;
  }
}
export function writeTemplate(storage, input) {
  buildMatchQuery(input);
  const values = Object.fromEntries(Object.keys(initialPreferences()).map(key => [key, input[key]]));
  storage.setItem(templateKey, JSON.stringify({version: 1, values}));
  return values;
}
export function removeTemplate(storage) {
  storage.removeItem(templateKey);
}
export const equalPreferences = (first, second) =>
  Boolean(first && second && Object.keys(emptyPreferences).every(key => first[key] === second[key]));

export const shownResults = (response, showMatched) => (response?.results ?? [])
  .filter(row => !showMatched || (row.score_percent !== null && row.score_percent > 0));
