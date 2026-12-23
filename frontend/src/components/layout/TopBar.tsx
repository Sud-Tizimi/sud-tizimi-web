import { useTranslation } from 'react-i18next';
import { Activity, Menu } from 'lucide-react';
import { IconButton } from '@/components/ui/IconButton';
import { Badge } from '@/components/ui/Badge';
import { UserMenu } from './UserMenu';
import { NotificationsBell } from './NotificationsBell';
import { useApiReady } from '@/hooks/queries';
import { cn } from '@/lib/cn';

const LANGS: Array<{ code: 'en' | 'uz' | 'ru'; label: string }> = [
  { code: 'en', label: 'EN' },
  { code: 'uz', label: 'UZ' },
  { code: 'ru', label: 'RU' },
];

interface TopBarProps {
  onOpenNav: () => void;
}

export function TopBar({ onOpenNav }: TopBarProps) {
  const { t, i18n } = useTranslation();
  const systemOnline = !useApiReady().isError;

  const setLang = (code: 'en' | 'uz' | 'ru') => {
    void i18n.changeLanguage(code);
    localStorage.setItem('sud-lang', code);
  };

  return (
    <header className="h-16 bg-white border-b border-outline-soft px-6 flex items-center gap-4 sticky top-0 z-10">
      <IconButton
        icon={<Menu className="h-5 w-5" />}
        label={t('nav.menu')}
        className="lg:hidden"
        onClick={onOpenNav}
      />

      <div className="flex-1" />

      {/* System status pill — CP1 MVP-relevant */}
      <div
        className={cn(
          'hidden md:inline-flex items-center gap-2 h-9 px-3 rounded-md border text-body-md',
          systemOnline
            ? 'bg-emerald-50 border-emerald-200 text-emerald-600'
            : 'bg-error-container border-red-200 text-error',
        )}
      >
        <Activity className="h-4 w-4" />
        <span className="font-medium">{t('system.status')}</span>
        <Badge variant={systemOnline ? 'success' : 'error'} dot>
          {systemOnline ? t('system.online') : t('system.offline')}
        </Badge>
      </div>

      {/* Language switcher */}
      <div className="inline-flex items-center bg-surface-container rounded-md p-0.5">
        {LANGS.map(({ code, label }) => (
          <button
            key={code}
            type="button"
            onClick={() => setLang(code)}
            className={cn(
              'h-8 px-2.5 rounded text-caption font-mono uppercase tracking-wide transition-colors',
              i18n.language === code
                ? 'bg-white text-ink shadow-soft'
                : 'text-ink-muted hover:text-ink',
            )}
            aria-label={`${t('common.language')}: ${label}`}
          >
            {label}
          </button>
        ))}
      </div>

      <UserMenu variant="topbar" className="hidden lg:inline-flex" />

      <NotificationsBell />
    </header>
  );
}
