import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { Ionicons } from '@expo/vector-icons';
import { PersistQueryClientProvider } from '@tanstack/react-query-persist-client';
import { queryClient, asyncStoragePersister } from './src/api/queryClient';
import { tokenStorage } from './src/api/tokenStorage';
import { LoginScreen } from './src/screens/LoginScreen';
import { JobsScreen } from './src/screens/JobsScreen';
import { ProviderEarningsScreen } from './src/screens/ProviderEarningsScreen';

type Tab = 'JOBS' | 'EARNINGS';

function Main() {
  const [tab, setTab] = useState<Tab>('JOBS');
  const items: Array<{ key: Tab | 'LOGOUT'; label: string; icon: keyof typeof Ionicons.glyphMap }> = [
    { key: 'JOBS', label: 'কাজ', icon: 'construct' },
    { key: 'EARNINGS', label: 'আয় ও ওয়ালেট', icon: 'wallet' },
    { key: 'LOGOUT', label: 'লগআউট', icon: 'log-out-outline' },
  ];
  return (
    <View style={styles.flex}>
      <View style={styles.flex}>{tab === 'JOBS' ? <JobsScreen /> : <ProviderEarningsScreen />}</View>
      <View style={styles.tabBar}>
        {items.map((it) => {
          const active = it.key === tab;
          return (
            <TouchableOpacity
              key={it.key}
              style={styles.tabItem}
              onPress={() => (it.key === 'LOGOUT' ? tokenStorage.clearTokens() : setTab(it.key))}
            >
              <Ionicons name={it.icon} size={22} color={active ? '#0D9488' : '#64748B'} />
              <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>{it.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
}

export default function App() {
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null);

  useEffect(() => {
    tokenStorage.getAccessToken().then((t) => setLoggedIn(!!t));
    return tokenStorage.subscribe((isIn) => {
      if (!isIn) queryClient.clear();
      setLoggedIn(isIn);
    });
  }, []);

  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      <SafeAreaView style={styles.container} edges={['bottom']}>
        <PersistQueryClientProvider
          client={queryClient}
          persistOptions={{ persister: asyncStoragePersister, maxAge: 1000 * 60 * 60 * 24 }}
        >
          {loggedIn === null ? (
            <View style={styles.center}>
              <ActivityIndicator size="large" color="#0D9488" />
            </View>
          ) : loggedIn ? (
            <Main />
          ) : (
            <LoginScreen />
          )}
        </PersistQueryClientProvider>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC' },
  flex: { flex: 1 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  tabBar: {
    flexDirection: 'row', backgroundColor: '#FFFFFF', borderTopWidth: 1, borderTopColor: '#E2E8F0',
    paddingVertical: 8, paddingBottom: 12,
  },
  tabItem: { flex: 1, alignItems: 'center' },
  tabLabel: { fontSize: 11, fontWeight: '600', color: '#64748B', marginTop: 3 },
  tabLabelActive: { color: '#0D9488', fontWeight: '800' },
});
