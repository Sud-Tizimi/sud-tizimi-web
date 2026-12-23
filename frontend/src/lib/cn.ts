import { clsx, type ClassValue } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

// Without this list tailwind-merge takes our font sizes for text colors and
// drops one of the two: `text-white text-body-lg` would lose `text-white`.
// Keep in sync with `fontSize` in tailwind.config.ts (`mono` is in globals.css).
const FONT_SIZES = [
  'display-lg',
  'headline-lg',
  'headline-lg-mobile',
  'headline-md',
  'title-lg',
  'body-lg',
  'body-md',
  'label-md',
  'caption',
  'mono',
];

const twMerge = extendTailwindMerge({
  extend: { classGroups: { 'font-size': [{ text: FONT_SIZES }] } },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
