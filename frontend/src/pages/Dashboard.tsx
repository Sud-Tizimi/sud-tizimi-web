import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { format } from 'date-fns';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Database,
  Headphones,
  Play,
  Scale,
  ScanLine,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader, CardTitle, Badge, Button, EmptyState, StatCard } from '@/components/ui';
import { useApiReady, useAsrHealth, useCases, useOcrEngine } from '@/hooks/queries';
import { CASE_STATUS_BADGE } from '@/lib/caseStyles';
import { cn } from '@/lib/cn';
import type { CaseStatus } from '@/types/domain';

type ServiceState = 'checking' | 'online' | 'offline';

const RECENT_CASES = 6;

const SUMMARY_STATUSES: Array<{ status: CaseStatus; labelKey: string }> = [
  { status: 'under_review', labelKey: 'dashboard.awaitingReview' },
  { status: 'returned', labelKey: 'caseStatus.returned' },
  { status: 'uploaded', labelKey: 'caseStatus.uploaded' },
  { status: 'approved', labelKey: 'caseStatus.approved' },
];

function serviceState(query: { isPending: boolean; isError: boolean }, ok = true): ServiceState {
  if (query.isPending) return 'checking';
  return query.isError || !ok ? 'offline' : 'online';
}

export function Dashboard() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: cases = [], isLoading } = useCases();
  const ready = useApiReady();
  const asr = useAsrHealth();
  const ocr = useOcrEngine();

  const services = [
    {
      key: 'api',
      icon: <Database className="h-5 w-5" />,
      state: serviceState(ready),
    },
    {
      key: 'asr',
      icon: <Headphones className="h-5 w-5" />,
      state: serviceState(asr),
    },
    {
      key: 'ocr',
      icon: <ScanLine className="h-5 w-5" />,
      state: serviceState(ocr, ocr.data?.real_engine),
    },
  ];
  const anyOffline = services.some((s) => s.state === 'offline');
  const checking = !anyOffline && services.some((s) => s.state === 'checking');

  return (
    <div className="p-6 md:p-8 max-w-screen-2xl">
      <PageHeader
        title={t('dashboard.title')}
        subtitle={t('dashboard.subtitle')}
        actions={
          <Button
            size="lg"
            leftIcon={<Play className="h-5 w-5 fill-current" />}
            onClick={() => navigate('/sessions')}
          >
            {t('dashboard.startSession')}
          </Button>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {SUMMARY_STATUSES.map(({ status, labelKey }) => (
          <StatCard
            key={status}
            label={t(labelKey)}
            value={isLoading ? '…' : cases.filter((c) => c.status === status).length}
          />
        ))}
      </div>

      <Card padding="md" className="mb-6">
        <CardHeader>
          <div>
            <CardTitle>{t('dashboard.recentCases')}</CardTitle>
            <p className="text-body-md text-ink-muted mt-0.5">{t('dashboard.recentCasesHint')}</p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            rightIcon={<ArrowRight className="h-4 w-4" />}
            onClick={() => navigate('/cases')}
          >
            {t('dashboard.viewAll')}
          </Button>
        </CardHeader>
        {cases.length === 0 ? (
          <EmptyState
            icon={<Scale className="h-5 w-5" />}
            title={isLoading ? t('common.loading') : t('dashboard.noCases')}
          />
        ) : (
          <ul className="divide-y divide-outline-soft -mx-6">
            {cases.slice(0, RECENT_CASES).map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => navigate(`/cases/${c.id}`)}
                  className="w-full px-6 py-4 flex items-center gap-4 text-left hover:bg-surface-container-low transition-colors"
                >
                  <span className="h-9 w-9 rounded-md bg-primary-50 text-primary-500 inline-flex items-center justify-center shrink-0">
                    <Scale className="h-4 w-4" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-body-md font-medium text-ink truncate">
                      {c.citizenName}
                    </span>
                    <span className="block text-caption font-mono text-ink-muted truncate">
                      {c.caseNumber} · {c.description}
                    </span>
                  </span>
                  <span className="hidden md:block text-caption font-mono text-ink-muted shrink-0">
                    {format(new Date(c.updatedAt), 'yyyy-MM-dd HH:mm')}
                  </span>
                  <Badge variant={CASE_STATUS_BADGE[c.status].variant}>
                    {t(`caseStatus.${c.status}`)}
                  </Badge>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card padding="lg">
        <div className="flex items-center gap-4 mb-6">
          <div
            className={cn(
              'h-12 w-12 rounded-lg inline-flex items-center justify-center shrink-0',
              anyOffline ? 'bg-amber-50 text-amber-600' : 'bg-emerald-50 text-emerald-600',
            )}
          >
            {anyOffline ? <AlertTriangle className="h-6 w-6" /> : <Activity className="h-6 w-6" />}
          </div>
          <div className="min-w-0">
            <h2 className="text-title-lg text-ink">{t('system.status')}</h2>
            <p className="text-body-md text-ink-muted">
              {t(
                anyOffline
                  ? 'dashboard.someDown'
                  : checking
                    ? 'dashboard.checking'
                    : 'system.allSystems',
              )}
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {services.map(({ key, icon, state }) => (
            <div key={key} className="rounded-md border border-outline-soft bg-white p-4">
              <div className="flex items-center justify-between gap-2 mb-3">
                <span className="h-8 w-8 rounded-md bg-primary-50 text-primary-500 inline-flex items-center justify-center">
                  {icon}
                </span>
                {state === 'checking' ? (
                  <span className="text-caption text-ink-muted">{t('dashboard.checking')}</span>
                ) : (
                  <Badge variant={state === 'online' ? 'success' : 'error'} dot>
                    {t(`system.${state}`)}
                  </Badge>
                )}
              </div>
              <p className="text-body-md font-medium text-ink">{t(`dashboard.${key}Label`)}</p>
              <p className="text-caption text-ink-muted mt-0.5">{t(`dashboard.${key}Detail`)}</p>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
