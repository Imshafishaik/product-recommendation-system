import { Coffee, HeartHandshake, PackageOpen, Sparkles, TrendingUp, Utensils } from 'lucide-react'

export const initialCustomers = [
  { id: 'pc6RLlbo0fFeWaVUqG2KVasfSq8Z', name: 'Margaux Mercier', initials: 'MM', email: 'margaux.mercier@loyum.com', segment: 'Loyal', score: 98, spend: '$1,398', orders: 11, lastSeen: '7 days ago', tone: 'green' },
  { id: 'CSMCyM4CU7TgZ0ieQCwpMSW3xD3p', name: 'Inès Durand', initials: 'ID', email: 'ines.durand@loyum.com', segment: 'Loyal', score: 96, spend: '$445', orders: 10, lastSeen: '6 days ago', tone: 'green' },
  { id: 'nImYJKL1sxnz5KucCaXruPcnSwvy', name: 'Julie Petit', initials: 'JP', email: 'julie.petit@loyum.com', segment: 'Loyal', score: 94, spend: '$788', orders: 10, lastSeen: '12 days ago', tone: 'green' },
  { id: '4bvUmQBFO9r13kl8Bwr0RkCwwLeh', name: 'Alexis Bellurier', initials: 'AB', email: 'alexis.bellurier@loyum.com', segment: 'At risk', score: 62, spend: '$435', orders: 8, lastSeen: '20 days ago', tone: 'orange' },
  { id: 'ykNE1wjNlN03OVxJy5mAR2JIiQzL', name: 'Hugo Morel', initials: 'HM', email: 'hugo.morel@loyum.com', segment: 'Loyal', score: 92, spend: '$481', orders: 9, lastSeen: '51 days ago', tone: 'green' },
]

export const initialRecommendations = [
  { id: 'rec_01', title: 'Massage By Vai - Cadeau 1 (Détente Express)', category: 'Massage & Bien-être', uplift: '+28%', reason: 'Récompense bien-être plébiscitée par les clients fidèles du réseau', audience_segment: 'Loyal', color: 'blue', icon: HeartHandshake },
  { id: 'rec_02', title: 'Café des Arts - Dégustation Café & Pâtisserie', category: 'Café & Boissons', uplift: '+24%', reason: 'Forte affinité d\'achat croisé avec la restauration et la boulangerie', audience_segment: 'Growing', color: 'coral', icon: Coffee },
  { id: 'rec_03', title: 'Bistrot Chez Marcel - Cadeau 1 Découverte', category: 'Restauration & Gastronomie', uplift: '+21%', reason: 'Offre gourmande à fort pouvoir réactivateur pour profils en risque d\'attrition', audience_segment: 'At risk', color: 'yellow', icon: Utensils },
  { id: 'rec_04', title: 'Yoga Studio Lotus - Séance Découverte', category: 'Yoga & Fitness', uplift: '+19%', reason: 'Passerelle bien-être idéale pour engager les nouveaux membres Loyum', audience_segment: 'New', color: 'green', icon: Sparkles },
]

export const shopperProducts = [
  { id: 'iuPKdYR7osjOrU1xxDO0', name: 'Massage By Vai - Cadeau 1', category: 'Massage & Bien-être', price: 100, reason: 'Récompense détente & relaxation aux huiles' },
  { id: 'lkhU7QNqtUPQZIqpTdU7', name: 'Café des Arts - Cadeau 1', category: 'Café & Boissons', price: 100, reason: 'Dégustation café de spécialité torréfié' },
  { id: 's4RjAh8MFPuafjwPsept', name: 'Bistrot Chez Marcel - Cadeau 1', category: 'Restauration & Gastronomie', price: 100, reason: 'Menu du terroir fait maison' },
  { id: 'qpXc5hcHPOEVBljOlOAE', name: 'Boulangerie Le Fournil - Cadeau 1', category: 'Boulangerie & Pâtisserie', price: 100, reason: 'Pain au levain & viennoiseries artisanales' },
  { id: 'kMtsYfZPJpsA5w3x4Gxb', name: 'Librairie La Plume - Cadeau 1', category: 'Livres & Culture', price: 100, reason: 'Roman coup de cœur libraire & tote bag' },
  { id: 'eSCOStSs3dErO7Qyyolq', name: 'Yoga Studio Lotus - Cadeau 1', category: 'Yoga & Fitness', price: 100, reason: 'Séance yoga Vinyasa & infusion bio' },
  { id: 'YUNdUVw4YRw81aQ1FeBv', name: 'Fleuriste Pétales - Cadeau 1', category: 'Fleurs & Décoration', price: 100, reason: 'Bouquet de fleurs fraîches de saison' },
  { id: 'sGY3C2eOM06dWT0y3OOB', name: 'Salon Coiffure Élégance - Cadeau 1', category: 'Coiffure & Beauté', price: 100, reason: 'Shampooing traitant, coupe & coiffage styliste' },
]

export const API_BASE =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.PROD
    ? 'https://product-recommendation-system-t0cs.onrender.com'
    : 'http://localhost:8000')
export const AUTH_TOKEN_KEY = 'mindsit_access_token'
export const AUTH_USER_KEY = 'mindsit_auth_user'

export function authHeaders(json = false) {
  const token = localStorage.getItem(AUTH_TOKEN_KEY)
  return { ...(json ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) }
}

export function customerTone(segment) {
  return { Loyal: 'green', 'At risk': 'orange', Inactive: 'red', New: 'blue', Growing: 'blue' }[segment] || 'blue'
}

export function currentIsoTime() {
  return new Date().toISOString()
}
