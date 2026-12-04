import { File, Paths } from "expo-file-system";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";

import { AuthenticatedClothingImage } from "@/components/authenticated-clothing-image";
import { authPalette } from "@/components/auth-ui";
import {
  createStyledLook,
  type ClothingItem,
  type StyledLookStyle,
} from "@/lib/api";
import { layoutOnBody } from "@/lib/outfit-body-layout";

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
  width: "100%" | "48%" | "56%" | "64%" | "32%";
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
      <Text
        numberOfLines={1}
        style={[styles.name, compact && styles.compactName]}
      >
        {item.ItemName || item.CategoryName}
      </Text>
      <Text numberOfLines={1} style={styles.categoryLabel}>
        {item.CategoryName}
      </Text>
    </View>
  );
}

// One styled look at a time: each is rendered by AI models on the laptop, so
// asking for every suggestion at once makes the backend (and laptop) crawl.
let styledLookQueue: Promise<unknown> = Promise.resolve();
// Board (flat-lay collage) by default; the choice sticks for every card.
let preferredView: StyledLookStyle = "board";
function rememberView(view: StyledLookStyle) {
  preferredView = view;
}
function queueStyledLook<T>(task: () => Promise<T>): Promise<T> {
  const next = styledLookQueue.then(task, task);
  styledLookQueue = next.catch(() => undefined);
  return next;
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
  const [lookKey, setLookKey] = useState("");
  const [failedKey, setFailedKey] = useState("");
  const [view, setView] = useState<StyledLookStyle>(preferredView);
  const itemsKey = items
    .map((item) => item.ItemId)
    .sort((a, b) => a - b)
    .join(",");
  const requestKey = `${view}:${itemsKey}`;
  const lookReady = Boolean(lookUri) && lookKey === requestKey;
  const styling = !lookReady && failedKey !== requestKey;
  const failed = !lookReady && failedKey === requestKey;
  // While a new look renders, keep the previous one (dimmed) under a clear
  // loading overlay instead of jumping to a different layout.
  const showPrevious = styling && Boolean(lookUri);
  const switching = showPrevious && !lookKey.startsWith(`${view}:`);
  const viewLabel = view === "board" ? "Board" : "On body";
  const hasOuterwear = items.some((item) =>
    /outerwear/i.test(item.CategoryName ?? ""),
  );
  const chooseView = (next: StyledLookStyle) => {
    rememberView(next);
    setView(next);
  };

  // Ask the backend to compose the pieces on an invisible mannequin; until it
  // arrives (or if it fails) the quick on-device layout below is shown.
  useEffect(() => {
    let active = true;
    if (!token || items.length === 0) return undefined;
    const ids = items.map((item) => item.ItemId);
    const key = `${view}:${ids
      .slice()
      .sort((a, b) => a - b)
      .join(",")}`;
    queueStyledLook(() =>
      active
        ? createStyledLook(token, ids, view)
        : Promise.reject(new Error("skipped")),
    )
      .then(async (result) => {
        const name = result.image_url.split("/").pop() ?? `${itemsKey}.jpg`;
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
  }, [token, itemsKey, view]);
  const canvasHeight = canvasWidth * 2;
  const { placed, extras } = layoutOnBody(
    items,
    canvasWidth,
    canvasHeight,
    aspects,
  );

  return (
    <View style={[styles.canvas, compact && styles.canvasCompact]}>
      <View style={styles.canvasHeader}>
        <Text style={styles.heading}>Your Styled Look</Text>
        <View style={styles.viewToggle}>
          {(["board", "body"] as const).map((option) => (
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ selected: view === option }}
              key={option}
              onPress={() => chooseView(option)}
              style={[
                styles.viewChip,
                view === option && styles.viewChipActive,
              ]}
            >
              <Text
                style={[
                  styles.viewChipText,
                  view === option && styles.viewChipTextActive,
                ]}
              >
                {option === "board" ? "Board" : "On body"}
              </Text>
            </Pressable>
          ))}
        </View>
      </View>
      {items.length === 0 ? (
        <Text style={styles.empty}>Your selected pieces will appear here.</Text>
      ) : (
        <View style={styles.composition}>
          <View style={styles.stage}>
            {(lookReady || showPrevious) && lookUri ? (
              <Image
                accessibilityLabel="Your styled look"
                resizeMode="contain"
                source={{ uri: lookUri }}
                style={[
                  styles.body,
                  compact && styles.bodyCompact,
                  styles.lookImage,
                  view === "board" && styles.boardImage,
                  showPrevious && styles.dimmed,
                ]}
              />
            ) : null}
            <View
              onLayout={(event) =>
                setCanvasWidth(event.nativeEvent.layout.width)
              }
              style={[
                styles.body,
                compact && styles.bodyCompact,
                (lookReady || showPrevious) && styles.hidden,
                styling && styles.dimmed,
              ]}
            >
              {canvasWidth > 0
                ? placed.map((piece) => (
                    <View
                      key={piece.item.ItemId}
                      pointerEvents="none"
                      style={{
                        position: "absolute",
                        left: piece.x,
                        top: piece.y,
                        width: piece.width,
                        height: piece.height,
                        zIndex: piece.zIndex,
                        transform: [
                          { scale: sizeAdjustments[piece.item.ItemId] ?? 1 },
                        ],
                      }}
                    >
                      <AuthenticatedClothingImage
                        align="top"
                        item={piece.item}
                        onAspectRatio={(ratio) =>
                          setAspects((current) =>
                            Math.abs(
                              (current[piece.item.ItemId] ?? 0) - ratio,
                            ) < 0.01
                              ? current
                              : { ...current, [piece.item.ItemId]: ratio },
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
            {styling ? (
              <View
                accessibilityLiveRegion="polite"
                pointerEvents="none"
                style={styles.loadingOverlay}
              >
                <View style={styles.loadingCard}>
                  <ActivityIndicator
                    color={authPalette.charcoal}
                    size={compact ? "small" : "large"}
                  />
                  <Text
                    style={[
                      styles.loadingTitle,
                      compact && styles.loadingTitleCompact,
                    ]}
                  >
                    {switching
                      ? `Switching to ${viewLabel} view…`
                      : "Styling your look…"}
                  </Text>
                  {!compact ? (
                    <Text style={styles.loadingHint}>
                      This takes a few seconds the first time.
                    </Text>
                  ) : null}
                </View>
              </View>
            ) : null}
          </View>
          {extras.length > 0 && !lookReady && !showPrevious ? (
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
          {!compact && !styling ? (
            <Text style={styles.caption}>
              {failed
                ? "Could not style this look right now, so this is a quick preview. Try again later."
                : view === "board"
                  ? `${items.length} ${items.length === 1 ? "piece" : "pieces"} from your wardrobe`
                  : "Your own photos, arranged as they would be worn"}
            </Text>
          ) : null}
          {!compact && lookReady && hasOuterwear ? (
            <View style={styles.tip}>
              <Text style={styles.tipText}>
                <Text style={styles.tipLabel}>Tip: </Text>
                Jackets and cardigans are shown worn open. If a hoodie or
                pullover shows an open front, change its category from Outerwear
                to Tops.
              </Text>
            </View>
          ) : null}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  canvas: {
    backgroundColor: "#F0E8DF",
    borderRadius: 22,
    minHeight: 220,
    overflow: "hidden",
    padding: 14,
  },
  canvasCompact: {
    minHeight: 165,
    padding: 10,
  },
  canvasHeader: {
    alignItems: "baseline",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 8,
  },
  heading: {
    color: authPalette.charcoal,
    fontSize: 13,
    fontWeight: "600",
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
    textAlign: "center",
  },
  composition: {
    alignItems: "center",
  },
  body: {
    aspectRatio: 0.5,
    backgroundColor: "#ECECEC",
    borderRadius: 18,
    overflow: "hidden",
    width: "82%",
  },
  bodyCompact: {
    width: "62%",
  },
  hidden: {
    display: "none",
  },
  stage: {
    alignItems: "center",
    position: "relative",
    width: "100%",
  },
  dimmed: {
    opacity: 0.35,
  },
  loadingOverlay: {
    alignItems: "center",
    bottom: 0,
    justifyContent: "center",
    left: 0,
    position: "absolute",
    right: 0,
    top: 0,
  },
  loadingCard: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.92)",
    borderRadius: 16,
    gap: 8,
    paddingHorizontal: 18,
    paddingVertical: 14,
  },
  loadingTitle: {
    color: authPalette.charcoal,
    fontSize: 16,
    fontWeight: "700",
  },
  loadingTitleCompact: {
    fontSize: 12,
  },
  loadingHint: {
    color: authPalette.muted,
    fontSize: 12,
  },
  tip: {
    backgroundColor: "rgba(255,255,255,0.75)",
    borderRadius: 12,
    marginTop: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    width: "100%",
  },
  tipText: {
    color: authPalette.charcoal,
    fontSize: 12,
    lineHeight: 17,
  },
  tipLabel: {
    fontWeight: "700",
  },
  boardImage: {
    backgroundColor: "#F6F2EC",
    width: "100%",
  },
  viewToggle: {
    backgroundColor: "rgba(255,255,255,0.7)",
    borderRadius: 14,
    flexDirection: "row",
    padding: 2,
  },
  viewChip: {
    borderRadius: 12,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  viewChipActive: {
    backgroundColor: authPalette.charcoal,
  },
  viewChipText: {
    color: authPalette.muted,
    fontSize: 11,
    fontWeight: "600",
  },
  viewChipTextActive: {
    color: "#FFFFFF",
  },
  lookImage: {
    aspectRatio: 0.75,
    backgroundColor: "#ECECEC",
  },
  primaryRow: {
    alignItems: "flex-end",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    width: "100%",
  },
  accentRow: {
    alignItems: "flex-end",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    marginTop: 1,
    width: "100%",
  },
  piece: {
    alignItems: "center",
    justifyContent: "flex-end",
    paddingHorizontal: 2,
  },
  pieceCompact: {
    paddingHorizontal: 1,
  },
  imageStage: {
    alignItems: "center",
    justifyContent: "center",
    overflow: "visible",
    width: "100%",
  },
  image: {
    height: "100%",
    width: "100%",
  },
  name: {
    color: authPalette.charcoal,
    fontSize: 10,
    fontWeight: "500",
    marginTop: 2,
    maxWidth: "100%",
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
    textAlign: "center",
  },
});
