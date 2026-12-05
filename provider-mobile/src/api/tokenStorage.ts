import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import AsyncStorage from '@react-native-async-storage/async-storage';

const ACCESS_TOKEN_KEY = 'amader_mechanic_provider_access_token';
const REFRESH_TOKEN_KEY = 'amader_mechanic_provider_refresh_token';

// SecureStore (Keychain/Keystore) on phones; it does not exist on web, so fall back to AsyncStorage there.
const store = {
  get: (k: string) => (Platform.OS === 'web' ? AsyncStorage.getItem(k) : SecureStore.getItemAsync(k)),
  set: (k: string, v: string) => (Platform.OS === 'web' ? AsyncStorage.setItem(k, v) : SecureStore.setItemAsync(k, v)),
  del: (k: string) => (Platform.OS === 'web' ? AsyncStorage.removeItem(k) : SecureStore.deleteItemAsync(k)),
};

type Listener = (loggedIn: boolean) => void;
const listeners = new Set<Listener>();

export const tokenStorage = {
  async getAccessToken(): Promise<string | null> {
    return store.get(ACCESS_TOKEN_KEY);
  },
  async getRefreshToken(): Promise<string | null> {
    return store.get(REFRESH_TOKEN_KEY);
  },
  async setTokens(accessToken: string, refreshToken: string): Promise<void> {
    await Promise.all([store.set(ACCESS_TOKEN_KEY, accessToken), store.set(REFRESH_TOKEN_KEY, refreshToken)]);
    listeners.forEach((l) => l(true));
  },
  async clearTokens(): Promise<void> {
    await Promise.all([store.del(ACCESS_TOKEN_KEY), store.del(REFRESH_TOKEN_KEY)]);
    listeners.forEach((l) => l(false));
  },
  /** Called with true on login and false on logout or an expired session. */
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
