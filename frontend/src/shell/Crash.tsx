import { RotateCcw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button, Empty } from '@/ui';

export function Crash() {
  const { t } = useTranslation();
  return (
    <Empty icon={RotateCcw} title={t('crash.title')} text={t('crash.text')}>
      <Button kind="main" onClick={() => window.location.assign('/')}>{t('crash.action')}</Button>
    </Empty>
  );
}
