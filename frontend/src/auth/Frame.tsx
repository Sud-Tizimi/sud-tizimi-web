import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { LANGS, setLang } from '@/i18n';
import type { Lang } from '@/i18n';
import { Mark, Segments } from '@/ui';

/** Sign-in and sign-up share the evening sky on one side and the form on the other. */
export function Frame({ title, children }: { title: string; children: ReactNode }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="gate">
      <section className="gate-sky">
        <p className="brand"><Mark />Faysal AI</p>
        <h1>{t('gate.title')}</h1>
        <p>{t('gate.text')}</p>
      </section>
      <section className="gate-form">
        <Segments value={i18n.language as Lang} options={LANGS} onChange={setLang} label={t('account.language')} />
        <div>
          <h2>{title}</h2>
          {children}
        </div>
      </section>
    </div>
  );
}
