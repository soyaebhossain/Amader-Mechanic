'use client';

import React, { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Wrench,
  Disc,
  Zap,
  Truck,
  Fuel,
  Cpu,
  MapPin,
  Car,
  AlertTriangle,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Crosshair,
  Loader2,
} from 'lucide-react';
import { api, errorMessage, ServiceItem, toBnDigits } from '@/lib/api';
import { useAuth } from '@/lib/useAuth';
import PhoneLogin from '@/components/PhoneLogin';

const ICONS: Array<[RegExp, React.ElementType]> = [
  [/TIRE|TYRE/i, Disc],
  [/JUMP|BATTERY/i, Zap],
  [/TOW|RECOVERY/i, Truck],
  [/FUEL/i, Fuel],
  [/ELECTR/i, Cpu],
];
const iconFor = (code: string) => ICONS.find(([re]) => re.test(code))?.[1] || Wrench;

const VEHICLE_TYPES: Record<string, string> = {
  PRIVATE_CAR: 'Car',
  MOTORCYCLE: 'Motorbike',
  MICROBUS: 'Microbus',
  VAN: 'Pickup/Van',
  BUS: 'Bus',
  TRUCK: 'Truck',
};

// Fallback when the browser cannot share GPS: approximate centre of common areas
const AREAS: Array<{ name: string; lat: number; lng: number }> = [
  { name: 'ঢাকা - গুলশান / বনানী', lat: 23.7925, lng: 90.4078 },
  { name: 'ঢাকা - মিরপুর', lat: 23.8069, lng: 90.3687 },
  { name: 'ঢাকা - ধানমন্ডি / মোহাম্মদপুর', lat: 23.7561, lng: 90.3740 },
  { name: 'ঢাকা - তেজগাঁও / ফার্মগেট', lat: 23.7590, lng: 90.3926 },
  { name: 'ঢাকা - উত্তরা / বিমানবন্দর', lat: 23.8759, lng: 90.3795 },
  { name: 'ঢাকা - মতিঝিল / যাত্রাবাড়ী', lat: 23.7104, lng: 90.4330 },
  { name: 'ঢাকা-চট্টগ্রাম মহাসড়ক (কাঁচপুর)', lat: 23.7036, lng: 90.5133 },
  { name: 'পদ্মা সেতু এক্সপ্রেসওয়ে', lat: 23.6000, lng: 90.3150 },
  { name: 'চট্টগ্রাম শহর', lat: 22.3569, lng: 91.7832 },
  { name: 'সিলেট শহর', lat: 24.8949, lng: 91.8687 },
];

export default function RequestAssistancePage() {
  const router = useRouter();
  const { user, ready } = useAuth();

  // Wizard state
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [selectedCategory, setSelectedCategory] = useState('');
  const [vehicleCategory, setVehicleCategory] = useState('PRIVATE_CAR');
  const [vehicleReg, setVehicleReg] = useState('');
  const [address, setAddress] = useState('');
  const [landmark, setLandmark] = useState('');
  const [problemNotes, setProblemNotes] = useState('');
  const [urgency, setUrgency] = useState<'NORMAL' | 'HIGH' | 'CRITICAL'>('HIGH');
  const [coords, setCoords] = useState<{ lat: number; lng: number; source: 'gps' | 'area' } | null>(null);
  const [locating, setLocating] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<ServiceItem[]>('/catalog/services/')
      .then((items) => {
        setServices(items);
        if (items.length) setSelectedCategory((cur) => cur || items[0].id);
      })
      .catch(() => setServices([]));
  }, []);

  const categories = services.map((s) => ({
    id: s.id,
    name: s.name,
    icon: iconFor(s.code),
    price: `৳ ${toBnDigits(Math.round(Number(s.base_price)))}`,
  }));

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setError('এই ব্রাউজার লোকেশন দিতে পারে না। নিচের তালিকা থেকে এলাকা বেছে নিন।');
      return;
    }
    setLocating(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude, source: 'gps' });
        setLocating(false);
      },
      () => {
        setLocating(false);
        setError('লোকেশন পাওয়া যায়নি। ব্রাউজারে লোকেশন অনুমতি দিন, অথবা নিচের তালিকা থেকে এলাকা বেছে নিন।');
      },
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };

  const resolveVehicleId = async (): Promise<string | null> => {
    const plate = vehicleReg.trim();
    if (!plate) return null;
    try {
      const mine = await api<Array<{ id: string; license_plate: string }>>('/vehicles/');
      const found = mine.find((v) => v.license_plate === plate);
      if (found) return found.id;
      const created = await api<{ id: string }>('/vehicles/', {
        method: 'POST',
        json: { license_plate: plate, vehicle_type: VEHICLE_TYPES[vehicleCategory] || vehicleCategory },
      });
      return created.id;
    } catch {
      return null; // the plate is still sent in the description below
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!coords) {
      setError('মেকানিক পাঠাতে আপনার অবস্থান দরকার। "আমার লোকেশন নিন" চাপুন বা এলাকা বেছে নিন।');
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      const vehicleId = await resolveVehicleId();
      const vehicleNote = `[গাড়ি: ${VEHICLE_TYPES[vehicleCategory] || vehicleCategory}${vehicleReg ? `, ${vehicleReg}` : ''}]`;
      const created = await api<{ id: string }>('/service-requests/', {
        method: 'POST',
        json: {
          service_category_id: selectedCategory || null,
          vehicle_id: vehicleId,
          pickup_address: address,
          pickup_landmark: landmark,
          pickup_latitude: Number(coords.lat.toFixed(6)),
          pickup_longitude: Number(coords.lng.toFixed(6)),
          problem_description: `${vehicleNote} ${problemNotes}`.trim(),
          urgency: urgency === 'CRITICAL' ? 'CRITICAL_HIGHWAY' : urgency,
        },
      });
      router.push(`/tracking/${created.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setIsSubmitting(false);
    }
  };

  if (ready && !user) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-16">
        <PhoneLogin
          title="রিকোয়েস্ট পাঠাতে লগইন করুন"
          subtitle="মেকানিক যেন আপনার সাথে যোগাযোগ করতে পারে, তাই প্রথমে মোবাইল নম্বর যাচাই করা হবে।"
        />
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-16">
      <div className="text-center max-w-xl mx-auto mb-10 space-y-2">
        <span className="text-xs font-bold uppercase tracking-wider text-teal-600 bg-teal-50 px-3 py-1 rounded-full border border-teal-200">
          জরুরি সহায়তা ফর্ম
        </span>
        <h1 className="text-2xl sm:text-3xl font-black text-slate-900">
          রোডসাইড মেকানিক রিকোয়েস্ট
        </h1>
        <p className="text-sm text-slate-500">
          নিচের তথ্যগুলো পূরণ করুন। কয়েক মিনিটেই আপনার জিপিএস অবস্থানে মেকানিক পৌঁছাবে।
        </p>
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-3xl p-6 sm:p-10 border border-slate-200 shadow-sm space-y-8">
        {/* 1. Category Selection */}
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 mb-3 flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-teal-600 text-white text-xs flex items-center justify-center">১</span>
            সার্ভিস নির্বাচন করুন
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {categories.length === 0 && (
              <p className="text-xs text-slate-500 col-span-full">সার্ভিস তালিকা লোড হচ্ছে...</p>
            )}
            {categories.map((cat) => {
              const Icon = cat.icon;
              const isSelected = selectedCategory === cat.id;

              return (
                <button
                  type="button"
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`text-left p-4 rounded-2xl border transition flex items-center gap-3.5 ${
                    isSelected
                      ? 'border-teal-600 bg-teal-50/70 shadow-sm'
                      : 'border-slate-200 hover:border-slate-300 bg-slate-50/50'
                  }`}
                >
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                      isSelected ? 'bg-teal-600 text-white' : 'bg-white text-slate-600 border border-slate-200'
                    }`}
                  >
                    <Icon className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-xs font-bold text-slate-900 leading-tight">{cat.name}</div>
                    <div className="text-[11px] font-semibold text-teal-700 mt-1">{cat.price} থেকে</div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* 2. Vehicle details */}
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 mb-3 flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-teal-600 text-white text-xs flex items-center justify-center">২</span>
            গাড়ির তথ্য
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">গাড়ির ধরন</label>
              <select
                value={vehicleCategory}
                onChange={(e) => setVehicleCategory(e.target.value)}
                className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 bg-slate-50 font-medium focus:outline-none focus:border-teal-500"
              >
                <option value="PRIVATE_CAR">প্রাইভেট কার / সেডান</option>
                <option value="MOTORCYCLE">মোটরসাইকেল</option>
                <option value="MICROBUS">মাইক্রোবাস / হায়েস</option>
                <option value="VAN">পিকআপ / ভ্যান</option>
                <option value="BUS">বাস</option>
                <option value="TRUCK">ট্রাক</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">রেজিস্ট্রেশন নম্বর</label>
              <div className="relative">
                <input
                  type="text"
                  value={vehicleReg}
                  onChange={(e) => setVehicleReg(e.target.value)}
                  placeholder="যেমন: ঢাকা মেট্রো-গ ১১-২২৩৩"
                  className="w-full text-sm border border-slate-200 rounded-xl pl-9 pr-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500 font-medium"
                />
                <Car className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              </div>
            </div>
          </div>
        </div>

        {/* 3. Incident Location */}
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 mb-3 flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-teal-600 text-white text-xs flex items-center justify-center">৩</span>
            ঘটনাস্থল ও অবস্থান
          </h3>
          <div className="space-y-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">বর্তমান ঠিকানা / রোড নম্বর</label>
              <div className="relative">
                <input
                  type="text"
                  required
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="রাস্তার বিবরণ লিখুন"
                  className="w-full text-sm border border-slate-200 rounded-xl pl-9 pr-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500"
                />
                <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">নিকটবর্তী ল্যান্ডমার্ক (ঐচ্ছিক)</label>
              <input
                type="text"
                value={landmark}
                onChange={(e) => setLandmark(e.target.value)}
                placeholder="যেমন: ব্রিজের গোড়ায়, পেট্রোল পাম্পের উল্টো পাশে"
                className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={useMyLocation}
                disabled={locating}
                className={`flex items-center justify-center gap-2 text-sm font-bold rounded-xl px-4 py-2.5 border transition ${
                  coords?.source === 'gps'
                    ? 'border-emerald-500 bg-emerald-50 text-emerald-800'
                    : 'border-teal-600 text-teal-700 hover:bg-teal-50'
                }`}
              >
                {locating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Crosshair className="w-4 h-4" />}
                {coords?.source === 'gps' ? 'জিপিএস লোকেশন পাওয়া গেছে ✓' : 'আমার লোকেশন নিন (জিপিএস)'}
              </button>
              <select
                value={coords?.source === 'area' ? `${coords.lat},${coords.lng}` : ''}
                onChange={(e) => {
                  if (!e.target.value) return;
                  const [lat, lng] = e.target.value.split(',').map(Number);
                  setCoords({ lat, lng, source: 'area' });
                }}
                className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 bg-slate-50 font-medium focus:outline-none focus:border-teal-500"
              >
                <option value="">অথবা এলাকা বেছে নিন</option>
                {AREAS.map((a) => (
                  <option key={a.name} value={`${a.lat},${a.lng}`}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* 4. Problem & Urgency */}
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 mb-3 flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-teal-600 text-white text-xs flex items-center justify-center">৪</span>
            সমস্যার বিবরণ ও জরুরিতা
          </h3>

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">সমস্যার লক্ষণ</label>
              <textarea
                rows={3}
                value={problemNotes}
                onChange={(e) => setProblemNotes(e.target.value)}
                placeholder="যেমন: গাড়ি স্টার্ট হচ্ছে না, ব্যাটারি থেকে শব্দ হচ্ছে..."
                className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 bg-slate-50 focus:outline-none focus:border-teal-500"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">জরুরিতা স্তর</label>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <button
                  type="button"
                  onClick={() => setUrgency('NORMAL')}
                  className={`p-3 rounded-xl border text-xs font-bold transition text-left ${
                    urgency === 'NORMAL' ? 'border-teal-600 bg-teal-50 text-teal-800' : 'border-slate-200 text-slate-600'
                  }`}
                >
                  সাধারণ (Normal)
                </button>
                <button
                  type="button"
                  onClick={() => setUrgency('HIGH')}
                  className={`p-3 rounded-xl border text-xs font-bold transition text-left ${
                    urgency === 'HIGH' ? 'border-amber-500 bg-amber-50 text-amber-800' : 'border-slate-200 text-slate-600'
                  }`}
                >
                  জরুরি (High Priority)
                </button>
                <button
                  type="button"
                  onClick={() => setUrgency('CRITICAL')}
                  className={`p-3 rounded-xl border text-xs font-bold transition text-left ${
                    urgency === 'CRITICAL' ? 'border-red-600 bg-red-50 text-red-800' : 'border-slate-200 text-slate-600'
                  }`}
                >
                  বিপদজনক স্থান (Highway Hazard)
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Submit */}
        <div className="pt-4 border-t border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="text-xs text-slate-500 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            যেকোনো সময় কোনো চার্জ ছাড়াই বাতিল করা যাবে
          </div>

          {error && (
            <p className="text-xs font-semibold text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2 sm:max-w-sm">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting || !ready}
            className="w-full sm:w-auto flex items-center justify-center gap-2 bg-teal-600 hover:bg-teal-700 text-white font-extrabold px-8 py-4 rounded-xl shadow-md transition disabled:bg-slate-400"
          >
            {isSubmitting ? 'মেকানিক খোঁজা হচ্ছে...' : 'অনুরোধ নিশ্চিত করুন'}
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
