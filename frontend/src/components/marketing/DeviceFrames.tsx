import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import { alpha } from "@mui/material/styles";

/** Screenshot in a minimal browser window. Images are 2560x1600 captures. */
export function BrowserFrame({ src, alt, eager }: { src: string; alt: string; eager?: boolean }) {
  return (
    <Box
      sx={{
        borderRadius: 3,
        overflow: "hidden",
        border: 1,
        borderColor: alpha("#fff", 0.12),
        bgcolor: "#0c0c0d",
        boxShadow: "0 40px 100px -40px rgba(0,0,0,0.7), 0 0 0 1px rgba(0,0,0,0.04)",
      }}
    >
      <Stack direction="row" spacing={0.75} sx={{ px: 1.5, py: 1.1, bgcolor: "#151518", borderBottom: 1, borderColor: alpha("#fff", 0.08) }}>
        {["#ff5f57", "#febc2e", "#28c840"].map((c) => (
          <Box key={c} sx={{ width: 10, height: 10, borderRadius: "50%", bgcolor: c, opacity: 0.85 }} />
        ))}
      </Stack>
      <Box
        component="img"
        src={src}
        alt={alt}
        width={2560}
        height={1600}
        loading={eager ? "eager" : "lazy"}
        decoding="async"
        {...((eager ? { fetchpriority: "high" } : {}) as Record<string, string>)}
        sx={{ display: "block", width: "100%", height: "auto" }}
      />
    </Box>
  );
}

/** Screenshot in a phone bezel. Images are 780x1688 captures. */
export function PhoneFrame({ src, alt, width = 240, eager }: { src: string; alt: string; width?: number | Record<string, number>; eager?: boolean }) {
  return (
    <Box
      sx={{
        width,
        maxWidth: "100%",
        borderRadius: "34px",
        p: "7px",
        bgcolor: "#1b1b1f",
        border: 1,
        borderColor: alpha("#fff", 0.14),
        boxShadow: "0 36px 80px -30px rgba(0,0,0,0.75)",
      }}
    >
      <Box
        component="img"
        src={src}
        alt={alt}
        width={780}
        height={1688}
        loading={eager ? "eager" : "lazy"}
        decoding="async"
        sx={{ display: "block", width: "100%", height: "auto", borderRadius: "27px" }}
      />
    </Box>
  );
}
