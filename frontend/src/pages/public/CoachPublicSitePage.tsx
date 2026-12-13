import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useParams } from "react-router-dom";

import { CoachSiteView } from "../../components/coachSite/CoachSiteView";
import { fetchPublicCoachSite, type CoachPublicSiteRead } from "../../lib/coachSiteApi";

export function CoachPublicSitePage() {
  const { slug = "" } = useParams();
  const [site, setSite] = useState<CoachPublicSiteRead | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setSite(null);
    setError(false);
    void fetchPublicCoachSite(slug)
      .then((data) => !cancelled && setSite(data))
      .catch(() => !cancelled && setError(true));
    return () => {
      cancelled = true;
    };
  }, [slug]);

  useEffect(() => {
    if (site) document.title = site.name;
  }, [site]);

  if (error) {
    return (
      <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 4, textAlign: "center" }}>
        <Box>
          <Typography variant="h4" fontWeight={800} sx={{ mb: 1 }}>
            Page not found
          </Typography>
          <Typography color="text.secondary" sx={{ mb: 3 }}>
            This coach page is not published or does not exist.
          </Typography>
          <Button component={RouterLink} to="/" variant="contained" sx={{ textTransform: "none" }}>
            Go to Gym Coach
          </Button>
        </Box>
      </Box>
    );
  }

  if (!site) {
    return (
      <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        <CircularProgress />
      </Box>
    );
  }

  return <CoachSiteView site={site} />;
}
