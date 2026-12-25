PROFILE = {"diet": "veg", "allergens": [" Peanuts ", "peanuts"], "city": "Mumbai", "budget": 500}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_eval_token_creates_a_user_with_that_profile(client):
    token = client.post("/api/eval/token", json=PROFILE).json()["token"]
    me = client.get("/api/me", headers=bearer(token)).json()
    assert me["diet"] == "veg"
    assert me["allergens"] == ["peanuts"]
    assert me["budget"] == 500


def test_each_eval_token_is_a_different_user(client):
    ids = []
    for _ in range(2):
        token = client.post("/api/eval/token", json=PROFILE).json()["token"]
        ids.append(client.get("/api/me", headers=bearer(token)).json()["id"])
    assert ids[0] != ids[1]


def test_diet_is_required_and_checked(client):
    assert client.post("/api/eval/token", json={"city": "Mumbai"}).status_code == 422
    assert client.post("/api/eval/token", json={**PROFILE, "diet": "keto"}).status_code == 422


def test_no_token_or_bad_token_is_rejected(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=bearer("made-up")).status_code == 401


def test_signup_login_and_profile_update(client):
    account = {"email": "A@Example.com", "password": "test-password-1", **PROFILE}
    assert client.post("/api/signup", json=account).status_code == 201
    assert client.post("/api/signup", json=account).status_code == 409

    login = {"email": "a@example.com", "password": "test-password-1"}
    token = client.post("/api/login", json=login).json()["token"]
    assert client.post("/api/login", json={**login, "password": "wrong-password"}).status_code == 401

    updated = client.put("/api/me", headers=bearer(token), json={**PROFILE, "diet": "jain"})
    assert updated.json()["diet"] == "jain"


def test_a_taken_email_is_known_at_the_first_step(client):
    new = {"email": "First.Step@example.com", "password": "long-enough-1", "diet": "veg", "city": "Pune"}
    check = lambda email: client.post("/api/signup/check", json={"email": email})
    assert check(new["email"]).status_code == 204
    assert client.post("/api/signup", json=new).status_code == 201
    taken = check("first.step@EXAMPLE.com")
    assert taken.status_code == 409 and taken.json()["detail"] == "That email is already registered"
    assert check("not an email").status_code == 422


def test_nobody_can_try_a_long_list_of_emails(client):
    """The sign-up itself gives the same answer, so both count for one limit."""
    from app.main import email_checks_per_ip
    for number in range(email_checks_per_ip.calls):
        client.post("/api/signup/check", json={"email": f"person{number}@example.com"})
    assert client.post("/api/signup/check", json={"email": "one.more@example.com"}).status_code == 429
    new = {"email": "one.more@example.com", "password": "long-enough-1", "diet": "veg", "city": "Pune"}
    assert client.post("/api/signup", json=new).status_code == 429
