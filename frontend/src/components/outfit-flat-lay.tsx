import { File, Paths } from 'expo-file-system';
import { useEffect, useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import { AuthenticatedClothingImage } from '@/components/authenticated-clothing-image';
import { authPalette } from '@/components/auth-ui';
import { createStyledLook, type ClothingItem } from '@/lib/api';
import { layoutOnBody } from '@/lib/outfit-body-layout';

function FlatLayPiece({
  item,
  token,
  height,
  width,
  compact,
  scale,
}: {
  item: ClothingItem;
  token: string;
  height: number;
  width: '100%' | '48%' | '56%' | '64%' | '32%';
  compact: boolean;
  scale: number;
}) {
  return (
    <View style={[styles.piece, { width }, compact && styles.pieceCompact]}>
      <View style={[styles.imageStage, { height }]}>
        <AuthenticatedClothingImage
          item={item}
          token={token}
          preferCutout={!compact}
          style={[styles.image, { transform: [{ scale }] }]}
        />
      </View>
      <Text numberOfLines={1} style={[styles.name, compact && styles.compactName]}>
        {item.ItemName || item.CategoryName}
      </Text>
      <Text numberOfLines={1} style={styles.categoryLabel}>
        {item.CategoryName}
      </Text>
    </View>
  );
}

export function OutfitFlatLay({
  items,
  token,
  compact = false,
  sizeAdjustments = {},
}: {
  items: ClothingItem[];
  token: string;
  compact?: boolean;
  sizeAdjustments?: Record<number, number>;
}) {
  const [canvasWidth, setCanvasWidth] = useState(0);
  const [aspects, setAspects] = useState<Record<number, number>>({});
  const [lookUri, setLookUri] = useState<string | null>(null);
  const [lookKey, setLookKey] = useState('');
  const [failedKey, setFailedKey] = useState('');
  const itemsKey = items.map((item) => item.ItemId).sort((a, b) => a - b).join(',');
  const lookReady = Boolean(lookUri) && lookKey === itemsKey;
  const styling = !lookReady && failedKey !== itemsKey;

  // Ask the backend to compose the pieces on an invisible mannequin; until it
  // arrives (or if it fails) the quick on-device layout below is shown.
  useEffect(() => {
    let active = true;
    if (!token || items.length === 0) return undefined;
    const ids = items.map((item) => item.ItemId);
    const key = ids.slice().sort((a, b) => a - b).join(',');
    createStyledLook(token, ids)
      .then(async (result) => {
        const name = result.image_url.split('/').pop() ?? `${key}.jpg`;
        const target = new File(Paths.cache, `styled-look-${name}`);
        const file = target.exists
          ? target
          : await File.downloadFileAsync(result.image_url, target, {
              headers: { Authorization: `Bearer ${token}` },
              idempotent: true,
            });
        if (active) {
          setLookUri(file.uri);
          setLookKey(key);
        }
      })
      .catch(() => {
        if (active) setFailedKey(key);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, itemsKey]);
  const canvasHeight = canvasWidth * 2;
  const { placed, extras } = layoutOnBody(items, canvasWidth, canvasHeight, aspects);

  return (
    <View style={[styles.canvas, compact && styles.canvasCompact]}>
      <View style={styles.canvasHeader}>
        <Text style={styles.heading}>Your Styled Look</Text>
        <Text style={styles.pieceCount}>
          {items.length} {items.length === 1 ? 'piece' : 'pieces'}
        </Text>
      </View>
      {items.length === 0 ? (
        <Text style={styles.empty}>Your selected pieces will appear here.</Text>
      ) : (
        <View style={styles.composition}>
          {lookReady && lookUri ? (
            <Image
              accessibilityLabel="Your styled look"
              resizeMode="contain"
              source={{ uri: lookUri }}
              style={[styles.body, compact && styles.bodyCompact, styles.lookImage]}
            />
          ) : null}
          <View
            onLayout={(event) => setCanvasWidth(event.nativeEvent.layout.width)}
            style={[styles.body, compact && styles.bodyCompact, lookReady && styles.hidden]}
          >
            {canvasWidth > 0
              ? placed.map((piece) => (
                  <View
                    key={piece.item.ItemId}
                    pointerEvents="none"
                    style={{
                      position: 'absolute',
                      left: piece.x,
                      top: piece.y,
                      width: piece.width,
                      height: piece.height,
                      zIndex: piece.zIndex,
                      transform: [{ scale: sizeAdjustments[piece.item.ItemId] ?? 1 }],
                    }}
                  >
                    <AuthenticatedClothingImage
                      align="top"
                      item={piece.item}
                      onAspectRatio={(ratio) =>
                        setAspects((current) =>
                          Math.abs((current[piece.item.ItemId] ?? 0) - ratio) < 0.01
                            ? current
                            : { ...current, [piece.item.ItemId]: ratio }
                        )
                      }
                      preferCutout
                      style={styles.image}
                      token={token}
                    />
                  </View>
                ))
              : null}
          </View>
          {extras.length > 0 ? (
            <View style={styles.accentRow}>
              {extras.map((item) => (
                <FlatLayPiece
                  compact={compact}
                  height={compact ? 70 : 100}
                  item={item}
                  key={item.ItemId}
                  scale={sizeAdjustments[item.ItemId] ?? 1}
                  token={token}
                  width="32%"
                />
              ))}
            </View>
          ) : null}
          {!compact ? (
            <Text style={styles.caption}>
              {styling && !lookReady
                ? 'Styling your look…'
                : 'Your own photos, arranged as they would be worn'}
            </Text>
          ) : null}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  canvas: {
    backgroundColor: '#F0E8DF',
    borderRadius: 22,
    minHeight: 220,
    overflow: 'hidden',
    padding: 14,
  },
  canvasCompact: {
    minHeight: 165,
    padding: 10,
  },
  canvasHeader: {
    alignItems: 'baseline',
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  heading: {
    color: authPalette.charcoal,
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
  },
  pieceCount: {
    color: authPalette.muted,
    fontSize: 9,
  },
  empty: {
    color: authPalette.muted,
    fontSize: 13,
    marginVertical: 76,
    textAlign: 'center',
  },
  composition: {
    alignItems: 'center',
  },
  body: {
    aspectRatio: 0.5,
    backgroundColor: '#ECECEC',
    borderRadius: 18,
    overflow: 'hidden',
    width: '82%',
  },
  bodyCompact: {
    width: '62%',
  },
  hidden: {
    display: 'none',
  },
  lookImage: {
    aspectRatio: 0.75,
    backgroundColor: '#ECECEC',
  },
  primaryRow: {
    alignItems: 'flex-end',
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    width: '100%',
  },
  accentRow: {
    alignItems: 'flex-end',
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    marginTop: 1,
    width: '100%',
  },
  piece: {
    alignItems: 'center',
    justifyContent: 'flex-end',
    paddingHorizontal: 2,
  },
  pieceCompact: {
    paddingHorizontal: 1,
  },
  imageStage: {
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'visible',
    width: '100%',
  },
  image: {
    height: '100%',
    width: '100%',
  },
  name: {
    color: authPalette.charcoal,
    fontSize: 10,
    fontWeight: '500',
    marginTop: 2,
    maxWidth: '100%',
  },
  compactName: {
    fontSize: 8,
  },
  categoryLabel: {
    color: authPalette.muted,
    fontSize: 8,
    marginTop: 1,
  },
  caption: {
    color: authPalette.muted,
    fontSize: 8,
    marginTop: 7,
    textAlign: 'center',
  },
});
