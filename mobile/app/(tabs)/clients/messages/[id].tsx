import { Stack, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

import { ApiError } from "@/lib/api";
import { getClient } from "@/lib/clients";
import { listMessages, sendMessage, type ChatMessage } from "@/lib/messages";
import { usePushRefresh } from "@/lib/push";

function fmtTime(iso: string) {
  // The API sends UTC without a zone.
  const d = new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export default function ClientMessagesScreen() {
  const id = Number(useLocalSearchParams<{ id: string }>().id);
  const [name, setName] = useState<string | null>(null);
  const [items, setItems] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await listMessages(id));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
    getClient(id).then(
      (c) => setName(c.name),
      () => {},
    );
  }, [id, load]);

  usePushRefresh("message", load);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    try {
      const msg = await sendMessage(id, text);
      setItems((prev) => [...prev, msg]);
      setInput("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setSending(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      keyboardVerticalOffset={Platform.OS === "ios" ? 90 : 0}
    >
      <Stack.Screen options={{ title: name ?? "Messages" }} />
      {error ? <Text style={styles.err}>{error}</Text> : null}
      {loading ? (
        <ActivityIndicator size="large" style={styles.flex} />
      ) : items.length === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.muted}>No messages yet.</Text>
        </View>
      ) : (
        <FlatList
          inverted
          data={[...items].reverse()}
          keyExtractor={(m) => String(m.id)}
          contentContainerStyle={styles.list}
          renderItem={({ item }) => {
            const mine = item.sender_type === "coach";
            return (
              <View style={[styles.row, mine ? styles.rowMine : styles.rowTheirs]}>
                <View style={[styles.bubble, mine ? styles.mine : styles.theirs]}>
                  <Text style={[styles.body, mine && styles.bodyMine]}>{item.body}</Text>
                </View>
                <Text style={styles.time}>{fmtTime(item.created_at)}</Text>
              </View>
            );
          }}
        />
      )}
      <View style={styles.composer}>
        <TextInput
          style={styles.input}
          multiline
          accessibilityLabel="Message"
          placeholder="Write a message…"
          placeholderTextColor="#9ca3af"
          value={input}
          onChangeText={setInput}
        />
        <Pressable
          style={[styles.send, (sending || !input.trim()) && styles.sendOff]}
          onPress={() => void send()}
          disabled={sending || !input.trim()}
        >
          <Text style={styles.sendText}>Send</Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  empty: { flex: 1, alignItems: "center", justifyContent: "center" },
  muted: { color: "#6b7280" },
  err: { color: "#b91c1c", padding: 12 },
  list: { padding: 16, gap: 12 },
  row: { maxWidth: "85%" },
  rowMine: { alignSelf: "flex-end", alignItems: "flex-end" },
  rowTheirs: { alignSelf: "flex-start", alignItems: "flex-start" },
  bubble: { borderRadius: 14, paddingHorizontal: 14, paddingVertical: 10 },
  mine: { backgroundColor: "#1d4ed8" },
  theirs: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#e5e7eb" },
  body: { fontSize: 15, lineHeight: 21, color: "#111827" },
  bodyMine: { color: "#fff" },
  time: { fontSize: 12, color: "#6b7280", marginTop: 4 },
  composer: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: 8,
    padding: 12,
    borderTopWidth: 1,
    borderTopColor: "#e5e7eb",
    backgroundColor: "#fff",
  },
  input: {
    flex: 1,
    maxHeight: 120,
    borderWidth: 1,
    borderColor: "#d1d5db",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 16,
    color: "#111827",
  },
  send: { backgroundColor: "#1d4ed8", borderRadius: 10, paddingHorizontal: 16, height: 44, justifyContent: "center" },
  sendOff: { opacity: 0.45 },
  sendText: { color: "#fff", fontWeight: "600" },
});
