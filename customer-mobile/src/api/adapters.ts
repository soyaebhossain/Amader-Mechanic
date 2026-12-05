/**
 * Converts backend API responses into the shapes the screens already use,
 * so the UI components do not need to know the backend field names.
 */
import { ServiceCategory } from '../types/service';
import { CreateVehiclePayload, CustomerVehicle, VehicleCategory } from '../types/vehicle';
import { Quote } from '../types/quote';
import { ServiceRequest } from '../types/request';

export interface ApiServiceItem {
  id: string;
  name: string;
  code: string;
  description: string;
  base_price: string;
}

export interface ApiVehicle {
  id: string;
  license_plate: string;
  vehicle_type: string;
  make: string;
  model: string;
  year: number | null;
  color: string;
}

export interface ApiQuote {
  id: string;
  service_request: string;
  estimated_labor_cost: string;
  estimated_parts_cost: string;
  total_amount: string;
  breakdown_notes: string;
  status: 'draft' | 'submitted' | 'approved' | 'rejected';
  created_at: string;
  updated_at: string;
}

export interface ApiServiceRequest {
  id: string;
  status: ServiceRequest['status'];
  urgency: ServiceRequest['urgency'];
  vehicle_id: string | null;
  vehicle_plate: string | null;
  service_category_id: string | null;
  service_name: string | null;
  pickup_address: string;
  pickup_landmark: string;
  problem_description: string;
  location: { latitude: number; longitude: number } | null;
  assigned_provider: {
    id: string;
    rating: string;
    latitude: number | null;
    longitude: number | null;
    user: { full_name: string; phone_number: string };
  } | null;
  created_at: string;
  updated_at: string;
}

const ICONS: Array<[RegExp, string, ServiceCategory['code']]> = [
  [/TIRE|TYRE/i, 'car-sport-outline', 'FLAT_TIRE'],
  [/JUMP|BATTERY/i, 'flash-outline', 'BATTERY_JUMPSTART'],
  [/TOW|RECOVERY/i, 'navigate-outline', 'TOWING_RECOVERY'],
  [/FUEL/i, 'speedometer-outline', 'EMERGENCY_FUEL'],
  [/ELECTR/i, 'hardware-chip-outline', 'ELECTRICAL_FAULT'],
];

export const toServiceCategory = (s: ApiServiceItem): ServiceCategory => {
  const match = ICONS.find(([re]) => re.test(s.code));
  return {
    id: s.id,
    name_bn: s.name,
    name_en: s.name,
    code: match ? match[2] : 'MECHANICAL_BREAKDOWN',
    description_bn: s.description,
    icon_name: match ? match[1] : 'construct-outline',
    base_price_bdt: Number(s.base_price),
    is_emergency: true,
  };
};

const VEHICLE_TYPES: Record<VehicleCategory, string> = {
  MOTORCYCLE: 'Motorbike',
  PRIVATE_CAR: 'Car',
  MICROBUS: 'Microbus',
  VAN: 'Pickup/Van',
  BUS: 'Bus',
  TRUCK: 'Truck',
  THREE_WHEELER: 'CNG',
};

const toCategory = (vehicleType: string): VehicleCategory => {
  const entry = (Object.entries(VEHICLE_TYPES) as Array<[VehicleCategory, string]>).find(
    ([, t]) => t.toLowerCase() === vehicleType.toLowerCase(),
  );
  return entry ? entry[0] : 'PRIVATE_CAR';
};

export const toVehicle = (v: ApiVehicle, index = 0): CustomerVehicle => ({
  id: v.id,
  category: toCategory(v.vehicle_type),
  make: v.make,
  model: v.model,
  year: v.year ?? undefined,
  registration_number: v.license_plate,
  color: v.color || undefined,
  is_primary: index === 0,
});

export const fromVehiclePayload = (p: CreateVehiclePayload) => ({
  license_plate: p.registration_number,
  vehicle_type: VEHICLE_TYPES[p.category] || p.category,
  make: p.make,
  model: p.model,
  year: p.year ?? null,
  color: p.color || '',
});

export const toQuote = (q: ApiQuote): Quote => {
  const labor = Number(q.estimated_labor_cost);
  const parts = Number(q.estimated_parts_cost);
  return {
    id: q.id,
    quote_number: q.id.slice(0, 8).toUpperCase(),
    version: 1,
    subtotal: labor + parts,
    vat_amount: 0,
    discount_amount: 0,
    total_amount: Number(q.total_amount),
    items: [
      { id: `${q.id}-labor`, description: q.breakdown_notes || 'মজুরি', item_type: 'LABOR', quantity: 1, unit_price: labor, total_price: labor },
      ...(parts > 0
        ? [{ id: `${q.id}-parts`, description: 'যন্ত্রাংশ', item_type: 'PARTS' as const, quantity: 1, unit_price: parts, total_price: parts }]
        : []),
    ],
    status: q.status.toUpperCase() as Quote['status'],
    created_at: q.created_at,
    approved_at: q.status === 'approved' ? q.updated_at : undefined,
  };
};

export const toServiceRequest = (r: ApiServiceRequest, quotes: ApiQuote[] = []): ServiceRequest => {
  const visibleQuote = quotes
    .filter((q) => q.service_request === r.id && q.status !== 'draft')
    .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  const p = r.assigned_provider;
  return {
    id: r.id,
    request_number: r.id.slice(0, 8).toUpperCase(),
    vehicle: {
      id: r.vehicle_id || '',
      category: 'PRIVATE_CAR',
      make: '',
      model: '',
      registration_number: r.vehicle_plate || '',
      is_primary: true,
    },
    service_category: {
      id: r.service_category_id || '',
      name_bn: r.service_name || 'রোডসাইড সহায়তা',
      name_en: r.service_name || 'Roadside assistance',
      code: 'MECHANICAL_BREAKDOWN',
      description_bn: '',
      icon_name: 'construct-outline',
      base_price_bdt: 0,
      is_emergency: true,
    },
    pickup_address: r.pickup_address,
    pickup_landmark: r.pickup_landmark || undefined,
    pickup_latitude: r.location?.latitude ?? 0,
    pickup_longitude: r.location?.longitude ?? 0,
    problem_description: r.problem_description,
    urgency: r.urgency,
    status: r.status,
    assigned_provider: p
      ? {
          id: p.id,
          name: p.user.full_name || 'মেকানিক',
          phone: p.user.phone_number,
          rating: Number(p.rating),
          total_completed_jobs: 0,
          current_location:
            p.latitude != null && p.longitude != null
              ? { latitude: p.latitude, longitude: p.longitude, updated_at: r.updated_at }
              : undefined,
        }
      : null,
    active_quote: visibleQuote ? toQuote(visibleQuote) : null,
    created_at: r.created_at,
    updated_at: r.updated_at,
  };
};
