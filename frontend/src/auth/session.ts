import { create } from 'zustand';
import type { User } from '@/api/types';

const KEY = 'sud-token';

interface Session {
  token: string | null;
  user: User | null;
  signIn: (token: string, user: User) => void;
  setUser: (user: User) => void;
  signOut: () => void;
}

export const useSession = create<Session>((set) => ({
  token: localStorage.getItem(KEY),
  user: null,
  signIn: (token, user) => {
    localStorage.setItem(KEY, token);
    set({ token, user });
  },
  setUser: (user) => set({ user }),
  signOut: () => {
    localStorage.removeItem(KEY);
    set({ token: null, user: null });
  },
}));

/** For screens behind the sign-in, where the user is always known. */
export function useMe(): User {
  const user = useSession((s) => s.user);
  if (!user) throw new Error('useMe outside a signed-in screen');
  return user;
}
