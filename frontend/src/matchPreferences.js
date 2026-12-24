export const formatNames = {onsite: 'На площадке', hybrid: 'Гибридный', remote: 'Удалённый'};

export const emptyPreferences = {
  course: '', direction: '', skills: '', work_format: '', min_stipend_rub: '',
};
export const initialPreferences = () => ({...emptyPreferences});

const rubles = new Intl.NumberFormat('ru-RU');
const byName = new Intl.Collator('ru', {sensitivity: 'base'});
const optional = ['direction', 'skills', 'work_format', 'min_stipend_rub'];
const normalized = text => String(text ?? '').normalize('NFC').trim().replace(/\s+/gu, ' ').toLocaleLowerCase('ru');
const units = text => Array.from(text).length;

export function stipendLabel(value) {
  return value == null ? 'Оплата не указана' : value === 0 ? 'Без оплаты' : rubles.format(value) + ' ₽ / мес.';
}

function uniqueNames(parts) {
  const values = new Map();
  for (const raw of parts) {
    const name = String(raw ?? '').trim();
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

// Suggestions come from published conditions, not an invented dictionary.
export function catalogChoices(places, course) {
  const eligible = places.filter(place => !course || (place.min_course != null && place.min_course <= Number(course)));
  return {
    directions: uniqueNames(eligible.map(place => place.direction)).sort(byName.compare),
    skills: uniqueNames(eligible.flatMap(place => String(place.skills ?? '').split(','))).sort(byName.compare),
  };
}

export function preferenceCount(values) {
  return optional.filter(key => key === 'skills' ? splitSkills(values.skills).length > 0 : String(values[key] ?? '').trim() !== '').length;
}

export function buildMatchQuery(values) {
  const query = new URLSearchParams();
  if (!/^[1-6]$/.test(values.course)) throw Error('Выберите курс от 1 до 6.');
  query.set('course', values.course);
  const direction = values.direction.trim();
  if (units(direction) > 120) throw Error('Название направления не должно быть длиннее 120 символов.');
  if (direction) query.set('direction', direction);

  const skills = splitSkills(values.skills);
  if (values.skills.trim() && !skills.length) throw Error('Введите название навыка или оставьте поле пустым.');
  if (skills.length > 20 || skills.some(value => units(value) > 80) || units(skills.join(', ')) > 500) {
    throw Error('Укажите до 20 навыков: до 80 символов каждый и до 500 символов вместе.');
  }
  if (skills.length) query.set('skills', skills.join(', '));

  if (values.work_format) query.set('work_format', values.work_format);
  const pay = values.min_stipend_rub.trim();
  if (pay !== '') {
    if (!/^[0-9]{1,10}$/.test(pay) || Number(pay) > 2147483647) {
      throw Error('Укажите целую сумму от 0 до 2 147 483 647 ₽ или оставьте поле пустым.');
    }
    query.set('min_stipend_rub', pay);
  }
  return query;
}

export function matchResponse(data) {
  if (!data || !Array.isArray(data.results) || !Number.isInteger(data.eligible_count) ||
      !Number.isInteger(data.excluded_by_course) || data.excluded_by_course < 0 ||
      data.eligible_count !== data.results.length ||
      data.results.some(row => !Number.isInteger(row?.placement?.id) || !row.placement.organization ||
        !Array.isArray(row.criteria) || row.criteria.some(criterion => !criterion || !Number.isFinite(criterion.weight)) ||
        (row.score_percent !== null && (!Number.isInteger(row.score_percent) || row.score_percent < 0 || row.score_percent > 100)))) {
    throw Error('Каталог вернул неполные данные. Повторите подбор.');
  }
  return data;
}
