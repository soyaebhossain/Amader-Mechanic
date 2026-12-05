import React, { useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { apiErrorMessage, authApi } from '../api/auth';

export function LoginScreen() {
  const [step, setStep] = useState<'phone' | 'otp'>('phone');
  const [phone, setPhone] = useState('');
  const [name, setName] = useState('');
  const [otp, setOtp] = useState('');
  const [masked, setMasked] = useState('');
  const [debugOtp, setDebugOtp] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sendCode = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authApi.requestOtp(phone);
      setMasked(res.masked_phone);
      setDebugOtp(res.debug_otp);
      setStep('otp');
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setLoading(false);
    }
  };

  const verify = async () => {
    setLoading(true);
    setError(null);
    try {
      await authApi.verifyOtp(phone, otp, name);
      // App switches to the main screens through the token listener
    } catch (e) {
      setError(apiErrorMessage(e));
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView style={styles.container} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <View style={styles.brand}>
        <View style={styles.logo}>
          <Ionicons name="construct" size={28} color="#0D9488" />
        </View>
        <Text style={styles.title}>আমাদের মেকানিক পার্টনার</Text>
        <Text style={styles.subtitle}>মেকানিক পার্টনার অ্যাপ: কাজের অফার, আয় ও পে-আউট।</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{step === 'phone' ? 'মোবাইল নম্বর দিয়ে লগইন' : 'কোড দিন'}</Text>
        <Text style={styles.cardHint}>
          {step === 'phone'
            ? 'আপনার নম্বরে একটি ৬ সংখ্যার কোড পাঠানো হবে।'
            : `${masked} নম্বরে পাঠানো কোডটি লিখুন।`}
        </Text>

        {step === 'phone' ? (
          <>
            <TextInput
              style={styles.input}
              keyboardType="phone-pad"
              autoComplete="tel"
              placeholder="01XXXXXXXXX"
              value={phone}
              onChangeText={setPhone}
            />
            <TextInput style={styles.input} placeholder="আপনার নাম (প্রথমবার হলে)" value={name} onChangeText={setName} />
          </>
        ) : (
          <>
            {debugOtp ? <Text style={styles.debug}>টেস্ট মোড: কোড {debugOtp}</Text> : null}
            <TextInput
              style={[styles.input, styles.otpInput]}
              keyboardType="number-pad"
              autoComplete="sms-otp"
              textContentType="oneTimeCode"
              maxLength={6}
              placeholder="••••••"
              value={otp}
              onChangeText={(t) => setOtp(t.replace(/\D/g, ''))}
            />
          </>
        )}

        {error ? <Text style={styles.error}>{error}</Text> : null}

        <TouchableOpacity
          style={[styles.button, (loading || (step === 'otp' && otp.length !== 6)) && styles.buttonDisabled]}
          disabled={loading || (step === 'otp' && otp.length !== 6)}
          onPress={step === 'phone' ? sendCode : verify}
        >
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>{step === 'phone' ? 'কোড পাঠান' : 'লগইন করুন'}</Text>}
        </TouchableOpacity>

        {step === 'otp' && (
          <View style={styles.row}>
            <TouchableOpacity onPress={() => setStep('phone')}>
              <Text style={styles.link}>নম্বর পরিবর্তন</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={sendCode} disabled={loading}>
              <Text style={[styles.link, styles.linkStrong]}>আবার কোড পাঠান</Text>
            </TouchableOpacity>
          </View>
        )}
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC', justifyContent: 'center', padding: 20 },
  brand: { alignItems: 'center', marginBottom: 24 },
  logo: {
    width: 56, height: 56, borderRadius: 16, backgroundColor: '#CCFBF1',
    justifyContent: 'center', alignItems: 'center', marginBottom: 10,
  },
  title: { fontSize: 22, fontWeight: '900', color: '#0F172A' },
  subtitle: { fontSize: 13, color: '#64748B', marginTop: 4 },
  card: { backgroundColor: '#fff', borderRadius: 20, padding: 20, borderWidth: 1, borderColor: '#E2E8F0' },
  cardTitle: { fontSize: 17, fontWeight: '800', color: '#0F172A' },
  cardHint: { fontSize: 12, color: '#64748B', marginTop: 4, marginBottom: 14 },
  input: {
    borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#F8FAFC', borderRadius: 12,
    paddingHorizontal: 14, paddingVertical: 12, fontSize: 15, marginBottom: 10, color: '#0F172A',
  },
  otpInput: { letterSpacing: 8, fontSize: 20, textAlign: 'center', fontWeight: '700' },
  debug: { fontSize: 12, color: '#92400E', backgroundColor: '#FEF3C7', padding: 8, borderRadius: 8, marginBottom: 10 },
  error: { fontSize: 12, color: '#B91C1C', backgroundColor: '#FEE2E2', padding: 8, borderRadius: 8, marginBottom: 10 },
  button: { backgroundColor: '#0D9488', borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 4 },
  buttonDisabled: { backgroundColor: '#94A3B8' },
  buttonText: { color: '#fff', fontWeight: '800', fontSize: 15 },
  row: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 14 },
  link: { fontSize: 12, color: '#64748B' },
  linkStrong: { color: '#0F766E', fontWeight: '700' },
});
