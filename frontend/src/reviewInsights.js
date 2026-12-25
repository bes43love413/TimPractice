import {numberRu} from './reviewFields.js';

export const ratingScale = [5, 4, 3, 2, 1];

// The public endpoint intentionally omits the author, application and pay.
export function publicRows(rows) {
  return rows.filter(row => Number.isInteger(row?.rating) && row.rating >= 1 && row.rating <= 5 && typeof row.tasks === 'string')
    .map(({rating, tasks}) => ({rating, tasks}));
}

export function ratingDistribution(rows) {
  const counts = Array(6).fill(0);
  rows.forEach(({rating}) => { if (Number.isInteger(rating) && rating >= 1 && rating <= 5) counts[rating]++; });
  const total = counts.reduce((a, b) => a + b, 0);
  return ratingScale.map(rating => ({
    rating, count: counts[rating], share: total ? counts[rating] * 100 / total : 0,
  }));
}

export const rowsWithRating = (rows, rating) => rating === '' ? rows : rows.filter(row => row.rating === Number(rating));

export function paymentInsight(amount, answered) {
  if (!Number.isInteger(answered) || answered < 1 || amount == null || !Number.isFinite(amount) || amount < 0) {
    return {value: 'Нет данных', note: 'Сумму никто не указал.'};
  }
  return {
    value: numberRu(amount) + ' ₽',
    note: (amount === 0 ? 'Указана нулевая оплата. ' : '') + 'Ответов об оплате: ' + numberRu(answered) + '.',
  };
}

export function questionInsight(metric, reviewCount=Infinity) {
  const {yes, answered, percent} = metric || {};
  if (answered === 0 && yes === 0 && percent === null) return {value: 'Нет данных', note: 'Пока нет ответов', percent: null};
  if (!Number.isSafeInteger(answered) || answered <= 0 || answered > reviewCount || !Number.isSafeInteger(yes) || yes < 0 || yes > answered ||
      !Number.isFinite(percent) || percent !== Math.round(1000 * yes / answered) / 10) {
    return {value: 'Нет данных', note: 'Ответы недоступны', percent: null};
  }
  return {value: numberRu(percent) + ' %', note: 'Ответили «да»: ' + numberRu(yes) + ' из ' + numberRu(answered), percent};
}

// No publication dates are exposed. Preserve the server sequence unless sorting by rating.
export function arrangePublicRows(rows, rating = '', sort = 'default') {
  const selected = rowsWithRating(rows, rating);
  if (sort === 'highest') return [...selected].sort((a,b) => b.rating - a.rating);
  if (sort === 'lowest') return [...selected].sort((a,b) => a.rating - b.rating);
  return selected;
}

export function checkedStats(value) {
  const count = value?.review_count;
  if (!Number.isInteger(count) || count < 0 ||
      !Number.isInteger(value.pay_answer_count) || value.pay_answer_count < 0 || value.pay_answer_count > count ||
      (count === 0 ? value.average_rating !== null : !Number.isFinite(value.average_rating) || value.average_rating < 1 || value.average_rating > 5) ||
      (value.pay_answer_count === 0 ? value.average_pay_rub !== null : !Number.isFinite(value.average_pay_rub) || value.average_pay_rub < 0)) {
    throw Error('Сводка содержит неполные данные. Обновите отзывы.');
  }
  return value;
}
