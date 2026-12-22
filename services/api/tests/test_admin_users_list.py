from __future__ import annotations

from tests.test_phase6_accounts import bearer, local_client, register

ADMIN_EMAIL = "volker@kerkhoff.es"
ADMIN_PASSWORD = "[redacted]"


async def _operator(local) -> dict[str, str]:
    login = await local.post(
        "/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert login.status_code == 200, login.text
    return bearer(login.json()["access_token"])


async def test_admin_users_list_paginates_to_ten_and_searches(client) -> None:
    async with local_client(
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    ) as (_app, local):
        operator = await _operator(local)
        for index in range(12):
            response = await register(
                local,
                f"member{index:02d}@team.test",
                name=f"Member {index:02d}",
            )
            assert response.status_code == 201, response.text

        first = await local.get("/v1/admin/users", headers=operator)
        assert first.status_code == 200, first.text
        first_body = first.json()
        assert first_body["total"] == 13
        assert first_body["limit"] == 10
        assert first_body["offset"] == 0
        assert len(first_body["items"]) == 10

        second = await local.get(
            "/v1/admin/users", params={"limit": 10, "offset": 10}, headers=operator
        )
        assert second.status_code == 200, second.text
        second_body = second.json()
        assert second_body["offset"] == 10
        assert len(second_body["items"]) == 3

        by_email = await local.get(
            "/v1/admin/users", params={"q": "member07@team.test"}, headers=operator
        )
        assert by_email.status_code == 200, by_email.text
        email_body = by_email.json()
        assert email_body["total"] == 1
        assert [item["email"] for item in email_body["items"]] == ["member07@team.test"]

        by_name = await local.get(
            "/v1/admin/users", params={"q": "member 11"}, headers=operator
        )
        assert by_name.status_code == 200, by_name.text
        name_body = by_name.json()
        assert name_body["total"] == 1
        assert name_body["items"][0]["email"] == "member11@team.test"

        case_insensitive = await local.get(
            "/v1/admin/users", params={"q": "TEAM.TEST", "limit": 5}, headers=operator
        )
        assert case_insensitive.status_code == 200
        assert case_insensitive.json()["total"] == 12
        assert len(case_insensitive.json()["items"]) == 5

        no_match = await local.get(
            "/v1/admin/users", params={"q": "nobody@nowhere.test"}, headers=operator
        )
        assert no_match.status_code == 200
        assert no_match.json()["items"] == []
        assert no_match.json()["total"] == 0

        assert (await local.get("/v1/admin/users?limit=51", headers=operator)).status_code == 422
        assert (await local.get("/v1/admin/users")).status_code == 401
