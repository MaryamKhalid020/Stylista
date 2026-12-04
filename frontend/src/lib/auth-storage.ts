import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const TOKEN_KEY = 'stylista_access_token';

function ensureMobilePlatform(): void {
  if (Platform.OS === 'web') {
    throw new Error('Secure token storage is available only in  mobile app.');
  }
}

export async function getAuthToken(): Promise<string | null> {
  ensureMobilePlatform();
  return SecureStore.getItemAsync(TOKEN_KEY);
}

export async function saveAuthToken(token: string): Promise<void> {
  ensureMobilePlatform();
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function clearAuthToken(): Promise<void> {
  ensureMobilePlatform();
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}

// "Remember me": the email and password are kept only in the phone's secure
// keychain (expo-secure-store), never in plain storage, so the app can sign in
// again by itself when the session expires.
const EMAIL_KEY = 'stylista_saved_email';
const PASSWORD_KEY = 'stylista_saved_password';

export async function saveCredentials(email: string, password: string): Promise<void> {
  ensureMobilePlatform();
  await SecureStore.setItemAsync(EMAIL_KEY, email);
  await SecureStore.setItemAsync(PASSWORD_KEY, password);
}

export async function getSavedCredentials(): Promise<{ email: string; password: string | null } | null> {
  ensureMobilePlatform();
  const email = await SecureStore.getItemAsync(EMAIL_KEY);
  if (!email) {
    return null;
  }
  return { email, password: await SecureStore.getItemAsync(PASSWORD_KEY) };
}

/** Forget the saved password (keeps the email so it is pre-filled). */
export async function forgetSavedPassword(): Promise<void> {
  ensureMobilePlatform();
  await SecureStore.deleteItemAsync(PASSWORD_KEY);
}

export async function clearSavedCredentials(): Promise<void> {
  ensureMobilePlatform();
  await SecureStore.deleteItemAsync(EMAIL_KEY);
  await SecureStore.deleteItemAsync(PASSWORD_KEY);
}

const OCCASIONS_KEY = 'stylista_custom_occasions';

export async function getCustomOccasions(): Promise<string[]> {
  if (Platform.OS === 'web') return [];
  try {
    const raw = await SecureStore.getItemAsync(OCCASIONS_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === 'string') : [];
  } catch {
    return [];
  }
}

export async function saveCustomOccasions(occasions: string[]): Promise<void> {
  if (Platform.OS === 'web') return;
  await SecureStore.setItemAsync(OCCASIONS_KEY, JSON.stringify(occasions.slice(0, 20)));
}
