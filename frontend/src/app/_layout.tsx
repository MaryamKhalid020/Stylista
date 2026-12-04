import { DarkTheme, DefaultTheme, Stack, ThemeProvider, router } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { useColorScheme } from 'react-native';
import { useEffect, useState } from 'react';

import { AnimatedSplashOverlay } from '@/components/animated-icon';
import { ApiError, getCurrentUser, loginUser } from '@/lib/api';
import {
  clearAuthToken,
  getAuthToken,
  getSavedCredentials,
  saveAuthToken,
} from '@/lib/auth-storage';

void SplashScreen.preventAutoHideAsync().catch(() => undefined);

export default function RootLayout() {
  const colorScheme = useColorScheme();

  const [sessionChecked, setSessionChecked] = useState(false);
  const [hasValidSession, setHasValidSession] = useState(false);

  useEffect(() => {
    let active = true;

    async function checkSession() {
      // Sign in again silently with remembered credentials when the saved
      // session is missing or expired.
      async function reLogin(): Promise<boolean> {
        const saved = await getSavedCredentials().catch(() => null);
        if (!saved?.password) {
          return false;
        }
        const response = await loginUser({ Email: saved.email, Password: saved.password });
        await saveAuthToken(response.access_token);
        return true;
      }

      try {
        const token = await getAuthToken();
        let valid = false;
        if (token) {
          try {
            await getCurrentUser(token);
            valid = true;
          } catch (sessionError) {
            if (sessionError instanceof ApiError && sessionError.status === 401) {
              await clearAuthToken().catch(() => undefined);
              valid = await reLogin();
            }
          }
        } else {
          valid = await reLogin();
        }
        if (active && valid) {
          setHasValidSession(true);
        }
      } catch {
        // Offline or wrong saved password: show the login screen.
      } finally {
        if (active) {
          setSessionChecked(true);
        }
      }
    }

    void checkSession();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!sessionChecked) {
      return;
    }

    void SplashScreen.hideAsync().catch(() => undefined);
    if (hasValidSession) {
      router.replace('/wardrobe');
    }
  }, [hasValidSession, sessionChecked]);

  if (!sessionChecked) {
    return <AnimatedSplashOverlay />;
  }

  return (
    <ThemeProvider value={colorScheme === 'dark' ? DarkTheme : DefaultTheme}>
      <AnimatedSplashOverlay />
      <Stack screenOptions={{ headerShown: false }} />
    </ThemeProvider>
  );
}
