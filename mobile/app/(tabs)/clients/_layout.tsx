import { Stack } from "expo-router";

import { HeaderLogout } from "@/components/HeaderLogout";

export const unstable_settings = { initialRouteName: "index" };

export default function ClientsStackLayout() {
  return (
    <Stack
      screenOptions={{
        headerRight: () => <HeaderLogout />,
      }}
    >
      <Stack.Screen name="index" options={{ title: "Clients" }} />
      <Stack.Screen name="new" options={{ title: "New client" }} />
      <Stack.Screen name="[id]" options={{ title: "Client" }} />
      <Stack.Screen name="messages/[id]" options={{ title: "Messages" }} />
      <Stack.Screen name="edit/[id]" options={{ title: "Edit client" }} />
    </Stack>
  );
}
