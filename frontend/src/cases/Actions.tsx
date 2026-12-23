import { useState } from 'react';
import { MoreHorizontal, Pencil, RotateCcw, Send, Stamp, Trash2, Undo2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { useDeleteCase, useMoveCase, usePeople } from '@/api/queries';
import type { Case, Doc } from '@/api/types';
import { useMe } from '@/auth/session';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { Button, Dialog, Field, Menu, toast } from '@/ui';
import type { MenuItem } from '@/ui';

type Ask = 'submit' | 'approve' | 'return' | 'reopen' | 'delete';
const MIN_REASON = 5;

/** The next step for this person sits in the heading and never scrolls away. */
export function Actions({ item, docs }: { item: Case; docs?: Doc[] }) {
  const { t } = useTranslation();
  const me = useMe();
  const navigate = useNavigate();
  const move = useMoveCase(item.id);
  const remove = useDeleteCase(item.id);
  const judge = usePeople('judges').data?.find((j) => j.id === item.assignedJudgeId)?.fullName ?? '';
  const [ask, setAsk] = useState<Ask | null>(null);
  // Keeps the text in place while the dialog fades out.
  const [shown, setShown] = useState<Ask>('approve');
  const [reason, setReason] = useState('');
  const [touched, setTouched] = useState(false);

  const open = (next: Ask) => {
    move.reset();
    remove.reset();
    setReason('');
    setTouched(false);
    setShown(next);
    setAsk(next);
  };
  const tooShort = reason.trim().length < MIN_REASON;
  const confirm = () => {
    if (shown === 'delete') {
      remove.mutate(undefined, { onSuccess: () => { toast('done.delete'); navigate('/cases', { replace: true }); } });
      return;
    }
    if (shown === 'return' && tooShort) {
      setTouched(true);
      return;
    }
    move.mutate(
      { move: shown, reason: shown === 'return' ? reason.trim() : undefined },
      { onSuccess: () => { setAsk(null); toast(`done.${shown}`); } },
    );
  };
  const failure = move.error ?? remove.error;
  const noFiles = docs?.length === 0;

  const items: MenuItem[] = [
    ...(can.edit(item, me) ? [{ label: t('case.edit'), icon: Pencil, onSelect: () => navigate(`/cases/${item.id}/edit`) }] : []),
    ...(can.reopen(item, me) ? [{ label: t('ask.reopen.action'), icon: RotateCcw, onSelect: () => open('reopen') }] : []),
    ...(can.remove(item, me) ? [{ label: t('ask.delete.action'), icon: Trash2, bad: true, onSelect: () => open('delete') }] : []),
  ];
  return (
    <div className="actions">
      <span className={`tag ${item.status}`}>{t(`status.${item.status}`)}</span>
      {can.return(item, me) && <Button kind="glass" icon={Undo2} onClick={() => open('return')}>{t('ask.return.action')}</Button>}
      {can.approve(item, me) && <Button kind="gold" icon={Stamp} onClick={() => open('approve')}>{t('ask.approve.action')}</Button>}
      {can.submit(item, me) && (
        <Button kind="gold" icon={Send} disabled={!docs || noFiles} title={noFiles ? t('case.needFiles') : undefined} onClick={() => open('submit')}>{t('ask.submit.action')}</Button>
      )}
      <Menu label={t('case.more')} icon={MoreHorizontal} items={items} />
      <Dialog
        open={ask !== null}
        title={t(`ask.${shown}.title`)}
        text={t(`ask.${shown}.text`, { judge })}
        onClose={() => setAsk(null)}
        actions={
          <>
            <Button kind="quiet" onClick={() => setAsk(null)}>{t('common.cancel')}</Button>
            <Button kind={shown === 'delete' ? 'bad' : shown === 'approve' ? 'gold' : 'main'} busy={move.isPending || remove.isPending} onClick={confirm}>{t(`ask.${shown}.action`)}</Button>
          </>
        }
      >
        {shown === 'return' && (
          <Field label={t('ask.return.reason')} error={touched && tooShort ? t('ask.return.short') : null}>
            <textarea className="input" maxLength={2000} value={reason} aria-invalid={touched && tooShort} onChange={(e) => setReason(e.target.value)} />
          </Field>
        )}
        {failure && <p className="note bad" role="alert" style={{ marginTop: 18 }}>{t(errorKey(failure))}</p>}
      </Dialog>
    </div>
  );
}
