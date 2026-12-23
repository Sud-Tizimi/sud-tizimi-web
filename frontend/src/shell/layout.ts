import { useEffect } from 'react';
import { create } from 'zustand';

/**
 * A page that needs the width (an open document, the reasoning chain) asks the
 * rail to fold, so there are never three columns of text side by side.
 */
export const useLayout = create<{ narrow: boolean }>(() => ({ narrow: false }));

export function useNarrowRail(narrow: boolean) {
  useEffect(() => {
    useLayout.setState({ narrow });
    return () => useLayout.setState({ narrow: false });
  }, [narrow]);
}
