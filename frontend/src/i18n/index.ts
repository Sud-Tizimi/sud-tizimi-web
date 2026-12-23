import { useCallback } from 'react';
import i18n from 'i18next';
import { initReactI18next, useTranslation } from 'react-i18next';
import { en } from './en';
import { ru } from './ru';
import { uz } from './uz';

export type Lang = 'uz' | 'ru' | 'en';
export const LANGS: Array<{ id: Lang; label: string }> = [
  { id: 'uz', label: 'Oʻzbekcha' },
  { id: 'ru', label: 'Русский' },
  { id: 'en', label: 'English' },
];

const KEY = 'sud-lang';
const saved = localStorage.getItem(KEY);
const lang: Lang = saved === 'ru' || saved === 'en' ? saved : 'uz';

void i18n.use(initReactI18next).init({
  resources: { uz: { translation: uz }, ru: { translation: ru }, en: { translation: en } },
  lng: lang,
  fallbackLng: 'uz',
  interpolation: { escapeValue: false },
});
document.documentElement.lang = lang;

export function setLang(next: Lang) {
  localStorage.setItem(KEY, next);
  document.documentElement.lang = next;
  void i18n.changeLanguage(next);
}

const UZ_MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];

/** Formats a server date. Browsers ship no reliable Uzbek month names, so those are ours. */
export function useWhen() {
  const { i18n: instance } = useTranslation();
  const language = instance.language;
  return useCallback(
    (iso: string, withTime = true) => {
      const date = new Date(iso);
      const time = date.toLocaleTimeString('ru', { hour: '2-digit', minute: '2-digit' });
      const otherYear = date.getFullYear() !== new Date().getFullYear();
      const day =
        language === 'uz'
          ? `${otherYear ? `${date.getFullYear()}-yil ` : ''}${date.getDate()}-${UZ_MONTHS[date.getMonth()]}`
          : date.toLocaleDateString(language, { day: 'numeric', month: 'long', ...(otherYear && { year: 'numeric' }) });
      return withTime ? `${day}, ${time}` : day;
    },
    [language],
  );
}

export default i18n;
