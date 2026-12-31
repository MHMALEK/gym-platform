import AccountCircleOutlinedIcon from "@mui/icons-material/AccountCircleOutlined";
import LogoutIcon from "@mui/icons-material/Logout";
import PauseCircleOutlineIcon from "@mui/icons-material/PauseCircleOutline";
import Button from "@mui/material/Button";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import BottomNavigation from "@mui/material/BottomNavigation";
import BottomNavigationAction from "@mui/material/BottomNavigationAction";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { ClipboardList, FileText, Home, MessageCircle, TrendingUp } from "lucide-react";
import { useLogout } from "@refinedev/core";
import { type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { ClientMeProvider, useClientMe } from "../../contexts/ClientMeContext";

function ClientShellInner({ children }: { children?: ReactNode }) {
  const { t } = useTranslation();
  const { me } = useClientMe();
  const { mutate: logout } = useLogout();
  const navigate = useNavigate();
  const location = useLocation();

  const navValue = (() => {
    const p = location.pathname;
    if (p.startsWith("/client/messages")) return "messages";
    if (p.startsWith("/client/plans")) return "plans";
    if (p.startsWith("/client/invoices")) return "invoices";
    if (p.startsWith("/client/progress")) return "progress";
    if (p.startsWith("/client/profile")) return false;
    return "home";
  })();

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default", pb: 8 }}>
      <AppBar
        position="sticky"
        color="default"
        elevation={0}
        sx={{ borderBottom: 1, borderColor: "divider" }}
      >
        <Toolbar sx={{ gap: 1 }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography variant="subtitle1" fontWeight={700} noWrap>
              {me?.coach_name ?? t("clientPortal.title")}
            </Typography>
            <Typography variant="caption" color="text.secondary" noWrap>
              {me?.name}
            </Typography>
          </Box>
          {me?.access === "active" ? (
            <IconButton
              component={RouterLink}
              to="/client/profile"
              aria-label={t("clientProfile.title")}
              size="small"
            >
              <AccountCircleOutlinedIcon fontSize="small" />
            </IconButton>
          ) : null}
          <IconButton
            aria-label={t("clientPortal.signOut")}
            onClick={() => logout()}
            size="small"
          >
            <LogoutIcon fontSize="small" />
          </IconButton>
        </Toolbar>
      </AppBar>

      {me && me.access !== "active" ? (
        <Box
          component="main"
          sx={{ p: 3, maxWidth: 480, mx: "auto", textAlign: "center", pt: 8 }}
        >
          <PauseCircleOutlineIcon
            color="disabled"
            sx={{ fontSize: 64, mb: 2 }}
          />
          <Typography variant="h5" fontWeight={800} sx={{ mb: 1 }}>
            {t("clientPortal.paused.title")}
          </Typography>
          <Typography color="text.secondary" sx={{ mb: 3 }}>
            {me.access === "coach_inactive"
              ? t("clientPortal.paused.coachInactive", { coach: me.coach_name })
              : t("clientPortal.paused.clientInactive", {
                  coach: me.coach_name,
                })}
          </Typography>
          <Button
            variant="outlined"
            startIcon={<LogoutIcon />}
            onClick={() => logout()}
            sx={{ textTransform: "none" }}
          >
            {t("clientPortal.signOut")}
          </Button>
        </Box>
      ) : (
        <>
          <Box
            component="main"
            sx={{ p: { xs: 2, md: 3 }, maxWidth: 900, mx: "auto" }}
          >
            {children ?? <Outlet />}
          </Box>

          <Paper
            sx={{
              position: "fixed",
              bottom: 0,
              left: 0,
              right: 0,
              zIndex: (t) => t.zIndex.appBar,
            }}
            elevation={8}
          >
            <BottomNavigation
              showLabels
              value={navValue}
              onChange={(_, value: string) => {
                if (value === "home") navigate("/client");
                if (value === "progress") navigate("/client/progress");
                if (value === "messages") navigate("/client/messages");
                if (value === "plans") navigate("/client/plans/workout");
                if (value === "invoices") navigate("/client/invoices");
              }}
            >
              <BottomNavigationAction
                label={t("clientPortal.nav.home")}
                value="home"
                icon={<Home size={20} strokeWidth={2} />}
              />
              <BottomNavigationAction
                label={t("clientPortal.nav.plans")}
                value="plans"
                icon={<ClipboardList size={20} strokeWidth={2} />}
              />
              <BottomNavigationAction
                label={t("clientPortal.nav.progress")}
                value="progress"
                icon={<TrendingUp size={20} strokeWidth={2} />}
              />
              <BottomNavigationAction
                label={t("clientPortal.nav.messages")}
                value="messages"
                icon={<MessageCircle size={20} strokeWidth={2} />}
              />
              <BottomNavigationAction
                label={t("clientPortal.nav.invoices")}
                value="invoices"
                icon={<FileText size={20} strokeWidth={2} />}
              />
            </BottomNavigation>
          </Paper>
        </>
      )}
    </Box>
  );
}

export function ClientShell({ children }: { children?: ReactNode }) {
  return (
    <ClientMeProvider>
      <ClientShellInner>{children}</ClientShellInner>
    </ClientMeProvider>
  );
}
