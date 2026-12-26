import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useCase, useCases, usePeople, useSaveCase } from '@/api/queries';
import type { CaseInput } from '@/api/queries';
import type { Case } from '@/api/types';
import { useMe } from '@/auth/session';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { Bones, Button, Empty, Field } from '@/ui';
import { Lock } from 'lucide-react';

export function CaseForm() {
  const { id } = useParams();
  return id ? <EditCase id={id} /> : <NewCase />;
}

function EditCase({ id }: { id: string }) {
  const { t } = useTranslation();
  const me = useMe();
  const { data, isError, error } = useCase(id);
  if (isError && !data) return <Empty icon={Lock} title={t(errorKey(error))} />;
  if (!data) return <div className="wrap"><Bones /></div>;
  if (!can.edit(data, me)) return <Empty icon={Lock} title={t('error.locked')} />;
  return <Form initial={data} />;
}

function NewCase() {
  const { t } = useTranslation();
  const me = useMe();
  const { data: cases, isPending } = useCases();
  if (me.role !== 'assistant') return <Empty icon={Lock} title={t('form.assistantOnly')} />;
  if (isPending) return <div className="wrap"><Bones /></div>;
  return <Form suggestedNumber={nextNumber((cases ?? []).map((c) => c.caseNumber))} />;
}

/** First free ``CASE-<year>-NNNN``. Others' numbers are unknown here; the server checks. */
function nextNumber(taken: string[]): string {
  const prefix = `CASE-${new Date().getFullYear()}-`;
  const last = Math.max(0, ...taken.filter((n) => n.startsWith(prefix)).map((n) => Number(n.slice(prefix.length)) || 0));
  return prefix + String(last + 1).padStart(4, '0');
}

function Form({ initial, suggestedNumber = '' }: { initial?: Case; suggestedNumber?: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: judges = [] } = usePeople('judges');
  const save = useSaveCase(initial?.id);
  const [form, setForm] = useState<CaseInput>({
    caseNumber: initial?.caseNumber ?? suggestedNumber,
    citizenName: initial?.citizenName ?? '',
    description: initial?.description ?? '',
    assignedJudgeId: initial?.assignedJudgeId ?? '',
  });
  useEffect(() => {
    // With one judge there is nothing to choose.
    if (judges.length === 1) setForm((f) => ({ ...f, assignedJudgeId: f.assignedJudgeId || judges[0].id }));
  }, [judges]);

  const set = (key: keyof CaseInput) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const numberTaken = save.error instanceof ApiError && save.error.detail === 'case_number_taken';
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = { ...form, caseNumber: form.caseNumber.trim(), citizenName: form.citizenName.trim() };
    save.mutate(body, { onSuccess: (saved) => navigate(`/cases/${saved.id}`) });
  };

  return (
    <>
      <header className="band">
        <h1>{t(initial ? 'form.editTitle' : 'form.newTitle')}</h1>
        <p>{t(initial ? 'form.editHint' : 'form.newHint')}</p>
      </header>
      <form className="wrap form" onSubmit={submit}>
        <Field label={t('form.citizen')}>
          <input className="input" required maxLength={255} autoFocus value={form.citizenName} onChange={set('citizenName')} />
        </Field>
        <Field label={t('form.description')} hint={t('form.descriptionHint')}>
          <textarea className="input" maxLength={10000} value={form.description} onChange={set('description')} />
        </Field>
        <div className="pair">
          <Field label={t('form.judge')}>
            <select className="input" required value={form.assignedJudgeId} onChange={set('assignedJudgeId')}>
              <option value="" disabled>{t('form.chooseJudge')}</option>
              {judges.map((j) => <option key={j.id} value={j.id}>{j.court ? `${j.fullName}, ${j.court}` : j.fullName}</option>)}
            </select>
          </Field>
          <Field label={t('form.number')} error={numberTaken ? t('error.numberTaken') : null}>
            <input className="input num" required maxLength={64} value={form.caseNumber} aria-invalid={numberTaken} onChange={set('caseNumber')} />
          </Field>
        </div>
        {save.isError && !numberTaken && <p className="note bad" role="alert">{t(errorKey(save.error))}</p>}
        <div className="row">
          <Button type="submit" kind="main" busy={save.isPending}>{t(initial ? 'common.save' : 'form.create')}</Button>
          <Button kind="quiet" onClick={() => navigate(-1)}>{t('common.cancel')}</Button>
        </div>
      </form>
    </>
  );
}
