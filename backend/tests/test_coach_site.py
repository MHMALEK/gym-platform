"""Coach public page: editor read, publish flow, and what the public endpoint exposes."""


async def test_new_coach_gets_default_page_with_branding(http, coach):
    r = await http.get("/me/site", headers=coach.headers)
    assert r.status_code == 200, r.text
    site = r.json()
    assert site["site_published"] is False
    assert site["invite_code"]
    assert site["name"]
    c = site["content"]
    assert c["hero"]["headline"] and c["hero"]["cta_label"]
    assert len(c["services"]) == 3
    assert "primary_color" in site and "logo_url" in site


async def test_unpublished_page_is_hidden_until_published(http, coach):
    h = coach.headers
    r = await http.patch("/me/site", headers=h, json={"public_slug": "page-hidden-check"})
    assert r.status_code == 200, r.text
    assert (await http.get("/public/site/page-hidden-check")).status_code == 404

    r = await http.patch("/me/site", headers=h, json={"site_published": True})
    assert r.json()["site_published"] is True
    pub = await http.get("/public/site/page-hidden-check")
    assert pub.status_code == 200
    body = pub.json()
    me = (await http.get("/me/site", headers=h)).json()
    assert body["invite_code"] == me["invite_code"]
    assert body["content"] == me["content"]
    assert "email" not in body  # only what the coach chose to put on the page


async def test_publishing_without_slug_derives_one(http, other_coach):
    r = await http.patch("/me/site", headers=other_coach.headers, json={"site_published": True})
    slug = r.json()["public_slug"]
    assert slug and r.json()["preview_path"] == f"/c/{slug}"
    assert (await http.get(f"/public/site/{slug}")).status_code == 200


async def test_editing_content_round_trips(http, coach):
    h = coach.headers
    content = (await http.get("/me/site", headers=h)).json()["content"]
    content["hero"]["headline"] = "Stronger every week"
    content["services"] = [{"title": "Online coaching", "description": "Plans and check-ins."}]
    r = await http.patch("/me/site", headers=h, json={"content": content})
    assert r.json()["content"]["hero"]["headline"] == "Stronger every week"
    assert r.json()["content"]["services"] == content["services"]
