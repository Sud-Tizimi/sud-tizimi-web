import type { SpeakerRole } from '@/types/domain';

export interface SpeakerDef {
  id: string;
  label: string;
  shortLabel: string;
  role: SpeakerRole;
}

export const DEMO_SPEAKERS: SpeakerDef[] = [
  { id: 'speaker-1', label: 'Speaker 1', shortLabel: 'SP1', role: 'speaker' },
  { id: 'speaker-2', label: 'Speaker 2', shortLabel: 'SP2', role: 'speaker' },
  { id: 'speaker-3', label: 'Speaker 3', shortLabel: 'SP3', role: 'speaker' },
  { id: 'speaker-4', label: 'Speaker 4', shortLabel: 'SP4', role: 'speaker' },
];
