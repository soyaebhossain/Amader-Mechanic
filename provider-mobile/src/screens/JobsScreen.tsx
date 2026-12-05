import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { SafeAreaView } from 'react-native-safe-area-context';
import * as Location from 'expo-location';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { apiErrorMessage } from '../api/auth';

interface ProviderProfile {
  id: string;
  provider_type: string;
  verification_status: 'pending' | 'verified' | 'suspended';
  is_online: boolean;
  user: { full_name: string; phone_number: string };
}

interface Job {
  id: string;
  status: string;
  urgency: string;
  service_name: string | null;
  vehicle_plate: string | null;
  pickup_address: string;
  pickup_landmark: string;
  problem_description: string;
  location: { latitude: number; longitude: number } | null;
  customer: { full_name: string; phone_number: string };
}

interface Offer {
  id: string;
  status: string;
  expires_at: string;
  service_request: Job;
}

const STATUS_TEXT: Record<string, string> = {
  assigned: 'কাজটি আপনার। গ্রাহকের দিকে রওনা দিন।',
  en_route: 'গ্রাহকের দিকে যাচ্ছেন',
  arrived: 'পৌঁছেছেন। গাড়ি দেখে খরচের কোটেশন দিন।',
  inspection: 'পরীক্ষা চলছে',
  awaiting_quote_approval: 'গ্রাহকের কোট অনুমোদনের অপেক্ষায়',
  in_progress: 'মেরামত চলছে',
  awaiting_payment: 'গ্রাহকের অনলাইন পেমেন্টের অপেক্ষায়',
};

const KEYS = {
  me: ['provider', 'me'] as const,
  offers: ['provider', 'offers'] as const,
  jobs: ['provider', 'active-jobs'] as const,
};

export function JobsScreen() {
  const qc = useQueryClient();
  const [refreshing, setRefreshing] = useState(false);

  const me = useQuery<ProviderProfile | null>({
    queryKey: KEYS.me,
    queryFn: async () => {
      try {
        const { data } = await apiClient.get<ProviderProfile>('/providers/me/');
        return data;
      } catch (e: any) {
        if (e.response?.status === 404) return null;
        throw e;
      }
    },
  });
  const verified = me.data?.verification_status === 'verified';
  const online = !!me.data?.is_online;

  const offers = useQuery<Offer[]>({
    queryKey: KEYS.offers,
    queryFn: async () => (await apiClient.get<Offer[]>('/dispatch/offers/')).data,
    enabled: verified,
    refetchInterval: online ? 10000 : false,
  });
  const jobs = useQuery<Job[]>({
    queryKey: KEYS.jobs,
    queryFn: async () => (await apiClient.get<Job[]>('/service-requests/provider/jobs/?active=1')).data,
    enabled: verified,
    refetchInterval: 15000,
  });

  // While online, share GPS every minute so dispatch can find nearby jobs and customers can see the distance
  useEffect(() => {
    if (!online) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    const ping = async () => {
      try {
        const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
        await apiClient.post('/service-requests/provider/location/', {
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
        });
      } catch {
        // try again on the next tick
      }
    };
    (async () => {
      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('লোকেশন অনুমতি দরকার', 'কাছের কাজের অফার পেতে লোকেশন অনুমতি দিন।');
        return;
      }
      ping();
      timer = setInterval(ping, 60000);
    })();
    return () => timer && clearInterval(timer);
  }, [online]);

  const refreshAll = () => qc.invalidateQueries({ queryKey: ['provider'] });
  const onError = (e: unknown) => Alert.alert('ব্যর্থ', apiErrorMessage(e));

  const register = useMutation({
    mutationFn: (provider_type: string) => apiClient.post('/providers/me/', { provider_type }),
    onSuccess: refreshAll,
    onError,
  });
  const setOnline = useMutation({
    mutationFn: (is_online: boolean) => apiClient.patch('/providers/me/', { is_online }),
    onSuccess: refreshAll,
    onError,
  });
  const accept = useMutation({
    mutationFn: (offerId: string) => apiClient.post(`/dispatch/offers/${offerId}/accept/`),
    onSuccess: refreshAll,
    onError,
  });
  const transition = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiClient.post(`/service-requests/${id}/transition/`, { status }),
    onSuccess: refreshAll,
    onError,
  });
  const sendQuote = useMutation({
    mutationFn: async (q: { jobId: string; labor: string; parts: string; notes: string }) => {
      const { data } = await apiClient.post<{ id: string }>('/quotes/', {
        service_request: q.jobId,
        estimated_labor_cost: q.labor || '0',
        estimated_parts_cost: q.parts || '0',
        breakdown_notes: q.notes,
      });
      await apiClient.post(`/quotes/${data.id}/submit/`);
    },
    onSuccess: refreshAll,
    onError,
  });

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshAll();
    setRefreshing(false);
  };

  if (me.isLoading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#0D9488" />
      </View>
    );
  }

  if (me.isError) {
    return (
      <View style={styles.center}>
        <Text style={styles.muted}>{apiErrorMessage(me.error)}</Text>
        <TouchableOpacity onPress={() => me.refetch()}>
          <Text style={styles.link}>আবার চেষ্টা করুন</Text>
        </TouchableOpacity>
      </View>
    );
  }

  const busy = transition.isPending || accept.isPending || sendQuote.isPending;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
    <ScrollView
      style={styles.container}
      contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#0D9488" />}
    >
      <Text style={styles.h1}>আমার কাজ</Text>

      {!me.data && (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>মেকানিক হিসেবে নিবন্ধন করুন</Text>
          <Text style={styles.muted}>নিবন্ধনের পর আমাদের টিম আপনার তথ্য যাচাই করবে। অনুমোদন পেলে কাজের অফার পাবেন।</Text>
          <View style={styles.row}>
            {[
              ['mechanic', 'মেকানিক'],
              ['towing', 'টোয়িং / রিকভারি'],
            ].map(([key, label]) => (
              <TouchableOpacity key={key} style={[styles.btn, styles.flex]} onPress={() => register.mutate(key)} disabled={register.isPending}>
                <Text style={styles.btnText}>{label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      )}

      {me.data && !verified && (
        <View style={[styles.card, styles.warnCard]}>
          <Ionicons name="time-outline" size={22} color="#B45309" />
          <Text style={styles.cardTitle}>
            {me.data.verification_status === 'suspended' ? 'অ্যাকাউন্ট স্থগিত' : 'ভেরিফিকেশনের অপেক্ষায়'}
          </Text>
          <Text style={styles.muted}>
            {me.data.verification_status === 'suspended'
              ? 'আপনার অ্যাকাউন্ট সাময়িকভাবে স্থগিত। হেল্পলাইন ১৬৭৮৯-এ যোগাযোগ করুন।'
              : 'আমাদের টিম আপনার তথ্য যাচাই করছে। অনুমোদন পেলে এখানে অনলাইন হওয়ার সুইচ দেখাবে।'}
          </Text>
        </View>
      )}

      {verified && (
        <View style={[styles.card, styles.onlineRow]}>
          <View style={styles.flex}>
            <Text style={styles.cardTitle}>{online ? 'আপনি অনলাইনে আছেন' : 'আপনি অফলাইনে'}</Text>
            <Text style={styles.muted}>{online ? 'কাছের কাজের অফার এখানে আসবে।' : 'কাজ পেতে অনলাইন হোন।'}</Text>
          </View>
          <Switch value={online} onValueChange={(v) => setOnline.mutate(v)} trackColor={{ true: '#14B8A6' }} />
        </View>
      )}

      {jobs.data?.map((job) => (
        <ActiveJobCard key={job.id} job={job} busy={busy} onTransition={(status) => transition.mutate({ id: job.id, status })} onQuote={(q) => sendQuote.mutate({ jobId: job.id, ...q })} />
      ))}

      {verified && (jobs.data?.length ?? 0) === 0 && (
        <>
          <Text style={styles.h2}>নতুন অফার</Text>
          {offers.isLoading && <ActivityIndicator color="#0D9488" />}
          {offers.data?.length === 0 && (
            <Text style={styles.muted}>{online ? 'এই মুহূর্তে কোনো অফার নেই। নতুন অফার এলে SMS-ও পাবেন।' : 'অনলাইন হলে অফার দেখাবে।'}</Text>
          )}
          {offers.data?.map((o) => (
            <View key={o.id} style={styles.card}>
              <Text style={styles.cardTitle}>{o.service_request.service_name || 'রোডসাইড সহায়তা'}</Text>
              <Text style={styles.line}>
                <Ionicons name="location" size={14} color="#DC2626" /> {o.service_request.pickup_address}
              </Text>
              {o.service_request.problem_description ? <Text style={styles.muted}>{o.service_request.problem_description}</Text> : null}
              <TouchableOpacity style={styles.btn} onPress={() => accept.mutate(o.id)} disabled={busy}>
                {accept.isPending ? <ActivityIndicator color="#fff" /> : <Text style={styles.btnText}>কাজটি গ্রহণ করুন</Text>}
              </TouchableOpacity>
            </View>
          ))}
        </>
      )}
    </ScrollView>
    </SafeAreaView>
  );
}

function ActiveJobCard({
  job,
  busy,
  onTransition,
  onQuote,
}: {
  job: Job;
  busy: boolean;
  onTransition: (status: string) => void;
  onQuote: (q: { labor: string; parts: string; notes: string }) => void;
}) {
  const [labor, setLabor] = useState('');
  const [parts, setParts] = useState('');
  const [notes, setNotes] = useState('');

  const openMap = () =>
    job.location && Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${job.location.latitude},${job.location.longitude}`);

  const confirm = (title: string, status: string) =>
    Alert.alert(title, 'নিশ্চিত?', [
      { text: 'না', style: 'cancel' },
      { text: 'হ্যাঁ', onPress: () => onTransition(status) },
    ]);

  return (
    <View style={[styles.card, styles.activeCard]}>
      <Text style={styles.badge}>{STATUS_TEXT[job.status] || job.status}</Text>
      <Text style={styles.cardTitle}>{job.service_name || 'রোডসাইড সহায়তা'}</Text>
      {job.vehicle_plate ? <Text style={styles.muted}>গাড়ি: {job.vehicle_plate}</Text> : null}
      <Text style={styles.line}>
        <Ionicons name="location" size={14} color="#DC2626" /> {job.pickup_address}
        {job.pickup_landmark ? ` (${job.pickup_landmark})` : ''}
      </Text>
      {job.problem_description ? <Text style={styles.muted}>{job.problem_description}</Text> : null}

      <View style={styles.row}>
        <TouchableOpacity style={[styles.btnOutline, styles.flex]} onPress={() => Linking.openURL(`tel:${job.customer.phone_number}`)}>
          <Ionicons name="call" size={16} color="#0F766E" />
          <Text style={styles.btnOutlineText}>{job.customer.full_name || 'গ্রাহক'}</Text>
        </TouchableOpacity>
        {job.location && (
          <TouchableOpacity style={[styles.btnOutline, styles.flex]} onPress={openMap}>
            <Ionicons name="navigate" size={16} color="#0F766E" />
            <Text style={styles.btnOutlineText}>ম্যাপে পথ</Text>
          </TouchableOpacity>
        )}
      </View>

      {job.status === 'assigned' && (
        <>
          <TouchableOpacity style={styles.btn} onPress={() => onTransition('en_route')} disabled={busy}>
            <Text style={styles.btnText}>রওনা দিয়েছি</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => confirm('কাজটি ছেড়ে দিতে চান?', 'matching')} disabled={busy}>
            <Text style={[styles.link, styles.danger]}>কাজটি ছেড়ে দিন</Text>
          </TouchableOpacity>
        </>
      )}
      {job.status === 'en_route' && (
        <TouchableOpacity style={styles.btn} onPress={() => onTransition('arrived')} disabled={busy}>
          <Text style={styles.btnText}>পৌঁছে গেছি</Text>
        </TouchableOpacity>
      )}
      {(job.status === 'arrived' || job.status === 'inspection') && (
        <View style={styles.quoteBox}>
          <Text style={styles.h3}>খরচের কোটেশন পাঠান</Text>
          <View style={styles.row}>
            <TextInput style={[styles.input, styles.flex]} keyboardType="numeric" placeholder="মজুরি ৳" value={labor} onChangeText={setLabor} />
            <TextInput style={[styles.input, styles.flex]} keyboardType="numeric" placeholder="যন্ত্রাংশ ৳" value={parts} onChangeText={setParts} />
          </View>
          <TextInput style={styles.input} placeholder="কী কাজ করবেন (যেমন: টিউবলেস প্যাচ)" value={notes} onChangeText={setNotes} />
          <TouchableOpacity
            style={[styles.btn, !(labor || parts) && styles.btnDisabled]}
            onPress={() => onQuote({ labor, parts, notes })}
            disabled={busy || !(labor || parts)}
          >
            <Text style={styles.btnText}>গ্রাহককে কোট পাঠান</Text>
          </TouchableOpacity>
        </View>
      )}
      {job.status === 'in_progress' && (
        <>
          <TouchableOpacity style={styles.btn} onPress={() => confirm('কাজ শেষ এবং নগদ টাকা পেয়েছেন?', 'completed')} disabled={busy}>
            <Text style={styles.btnText}>কাজ শেষ (নগদ পেয়েছি)</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.btnSecondary} onPress={() => onTransition('awaiting_payment')} disabled={busy}>
            <Text style={styles.btnSecondaryText}>কাজ শেষ, গ্রাহক অনলাইনে পেমেন্ট করবেন</Text>
          </TouchableOpacity>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC' },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 24 },
  h1: { fontSize: 22, fontWeight: '900', color: '#0F172A', marginBottom: 12 },
  h2: { fontSize: 16, fontWeight: '800', color: '#0F172A', marginTop: 8, marginBottom: 8 },
  h3: { fontSize: 14, fontWeight: '800', color: '#0F172A', marginBottom: 8 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, borderWidth: 1, borderColor: '#E2E8F0', marginBottom: 12, gap: 6 },
  warnCard: { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' },
  activeCard: { borderColor: '#14B8A6', borderWidth: 1.5 },
  onlineRow: { flexDirection: 'row', alignItems: 'center' },
  cardTitle: { fontSize: 16, fontWeight: '800', color: '#0F172A' },
  muted: { fontSize: 12, color: '#64748B' },
  line: { fontSize: 13, color: '#334155' },
  badge: {
    alignSelf: 'flex-start', fontSize: 11, fontWeight: '800', color: '#0F766E', backgroundColor: '#CCFBF1',
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8, overflow: 'hidden',
  },
  row: { flexDirection: 'row', gap: 8, marginTop: 6 },
  flex: { flex: 1 },
  btn: { backgroundColor: '#0D9488', borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 8 },
  btnDisabled: { backgroundColor: '#94A3B8' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 14 },
  btnSecondary: { borderRadius: 12, paddingVertical: 12, alignItems: 'center', marginTop: 8, borderWidth: 1, borderColor: '#CBD5E1' },
  btnSecondaryText: { color: '#334155', fontWeight: '700', fontSize: 13 },
  btnOutline: {
    flexDirection: 'row', gap: 6, justifyContent: 'center', alignItems: 'center',
    borderWidth: 1, borderColor: '#99F6E4', borderRadius: 12, paddingVertical: 10,
  },
  btnOutlineText: { color: '#0F766E', fontWeight: '700', fontSize: 13 },
  link: { color: '#0F766E', fontWeight: '700', fontSize: 12, marginTop: 10, textAlign: 'center' },
  danger: { color: '#B91C1C' },
  quoteBox: { marginTop: 10, padding: 12, backgroundColor: '#F8FAFC', borderRadius: 12 },
  input: {
    borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10,
    paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, marginBottom: 8, color: '#0F172A',
  },
});
