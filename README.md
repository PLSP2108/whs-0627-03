# Tiny Market

Tiny Market은 시큐어 코딩을 적용해 개발하는 간이 중고거래 플랫폼입니다. 현재 회원, 상품, 전체·1대1 실시간 채팅, 사용자·상품 신고와 자동 차단 기능이 구현되어 있습니다.

## 기술 구성

- 애플리케이션: Python 3.13, Django 5.2 LTS
- 운영 서버: AWS EC2, Daphne ASGI, Nginx
- 데이터베이스: Amazon RDS for PostgreSQL
- 상품 이미지: 비공개 Amazon S3, 만료형 서명 URL
- 실시간 메시지 전달: Django Channels, 선택적으로 ElastiCache Redis
- 비밀번호 해싱: Argon2
- 개발 데이터베이스: SQLite(로컬 실행 편의용)

운영 데이터는 EC2 로컬 디스크가 아니라 RDS에 저장합니다. 상품 이미지 파일은 S3에 저장하고, 데이터베이스에는 S3 객체 키와 상품 소유권 등의 메타데이터만 저장합니다. 로컬 개발에서는 `media/` 디렉터리를 사용합니다.

## 현재 구현된 URL

|URL|기능|접근 범위|
|---|---|---|
|`/`|홈|전체 공개|
|`/healthz/`|애플리케이션 상태 확인|전체 공개|
|`/accounts/register/`|회원가입|비로그인 사용자|
|`/accounts/login/`|로그인|비로그인 사용자|
|`/accounts/logout/`|로그아웃|POST 요청|
|`/accounts/users/<아이디>/`|공개 프로필|전체 공개|
|`/accounts/me/`|마이페이지 및 자기소개 변경|로그인 사용자|
|`/accounts/me/password/`|비밀번호 변경|로그인 사용자|
|`/products/`|공개 상품명 목록|전체 공개|
|`/products/search/`|상품명·설명 검색, 정렬 및 페이지네이션|전체 공개|
|`/products/<상품 UUID>/`|가격·사진·설명 상세|전체 공개|
|`/products/new/`|상품 등록|로그인 사용자|
|`/products/mine/`|내 상품 관리|로그인 사용자|
|`/products/<상품 UUID>/edit/`|상품 수정|상품 소유자|
|`/products/<상품 UUID>/delete/`|상품 삭제 확인은 GET, 처리는 POST|상품 소유자|
|`/chat/`|1대1 채팅 목록과 사용자 선택|로그인 사용자|
|`/chat/global/`|전체 사용자 채팅|로그인 사용자|
|`/chat/direct/<아이디>/`|1대1 채팅|대화 참여자|
|`/ws/chat/global/`|전체 채팅 WebSocket|로그인한 활성 사용자|
|`/ws/chat/direct/<채팅방 UUID>/`|1대1 채팅 WebSocket|해당 대화 참여자|
|`/reports/users/<아이디>/`|사용자 신고|로그인 사용자|
|`/reports/products/<상품 UUID>/`|상품 신고|로그인 사용자|
|`/reports/mine/`|내 신고 내역|로그인 사용자|
|`/wallet/`|현재 가상 잔액과 본인의 송금 내역|로그인 사용자|
|`/wallet/send/`|현재 비밀번호 재확인을 거치는 가상 송금|로그인 사용자, 변경은 POST|
|`/manage/login/`|전용 관리자 로그인|활성 관리자 계정|
|`/manage/`|관리 대시보드와 최근 감사 로그|활성 관리자|
|`/manage/reauthenticate/`|민감한 관리 작업 전 비밀번호 재확인|활성 관리자|
|`/manage/users/`|사용자 검색·조회 및 상태 관리|활성 관리자|
|`/manage/products/`|상품 검색·조회 및 차단·해제|활성 관리자|
|`/manage/reports/`|신고 조회 및 승인·반려|활성 관리자|
|`/manage/messages/`|채팅 검색·조회 및 숨김·해제|활성 관리자|
|`/manage/transfers/`|송금 내역 검색·읽기 전용 조회|활성 관리자|
|`/manage/users/<내부 ID>/status/<상태>/`|사용자 상태 변경|최근 재인증한 관리자, POST 전용|
|`/manage/products/<내부 ID>/status/<상태>/`|상품 차단·해제|최근 재인증한 관리자, POST 전용|
|`/manage/reports/<내부 ID>/status/<상태>/`|신고 승인·반려|최근 재인증한 관리자, POST 전용|
|`/manage/messages/<내부 ID>/hidden/<0 또는 1>/`|채팅 숨김·해제|최근 재인증한 관리자, POST 전용|

Django 기본 `/admin/` 경로는 공개 URL 구성에서 제거되어 있으며 요청 시 404를 반환한다. 모든 운영 작업은 역할 검사, CSRF 보호, 민감 작업 재인증 및 감사 로그가 적용되는 `/manage/` 영역에서 수행한다.

## 로컬 실행 방법

### 1. 가상환경 생성 및 패키지 설치

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Linux 또는 macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. 환경변수와 데이터베이스 준비

`.env.example`을 `.env`로 복사합니다. 로컬에서는 `DB_HOST`를 비워 두면 SQLite를 사용합니다.

```powershell
Copy-Item .env.example .env
python manage.py migrate
```

관리자 계정이 필요하면 다음 명령으로 생성합니다.

```powershell
python manage.py createsuperuser
```

생성한 관리자 계정은 Django 기본 `/admin/`이 아니라 보안 통제가 적용된 `/manage/login/`에서 사용합니다. 일반 사용자는 이 경로로 로그인하거나 관리 URL에 직접 접근할 수 없습니다.

### 3. 개발 서버 실행

```powershell
python manage.py runserver
```

브라우저에서 `http://127.0.0.1:8000/`에 접속합니다. Django 개발 서버는 운영 환경에서 사용하지 않습니다.

### 4. 테스트 실행

```powershell
python manage.py test
python manage.py check
```

운영 배포 전에는 운영 환경변수를 적용한 상태에서 다음 검사도 실행합니다.

```bash
python manage.py check --deploy
```

## AWS 전체 구조

```text
사용자
  │ HTTPS
  ▼
EC2 (Nginx → Daphne ASGI → Django/Channels)
  ├── TLS 연결 ── RDS PostgreSQL (private subnet)
  ├── IAM Role ── S3 private bucket (상품 이미지)
  └── 선택 연결 ── ElastiCache Redis (채팅 이벤트·Rate Limiting 공유)
```

권장 리전은 서비스 대상과 가까운 서울 리전 `ap-northeast-2`입니다. 아래 절차는 하나의 EC2에서 시작하는 과제용 구성이며, 트래픽 증가 시 Application Load Balancer와 여러 EC2로 확장할 수 있습니다.

## AWS 설정 방법

### 1. VPC와 서브넷

1. 하나의 VPC를 생성하거나 기본 VPC를 사용합니다.
2. EC2는 인터넷 게이트웨이로 접근 가능한 public subnet에 배치합니다.
3. RDS용 private subnet을 서로 다른 가용 영역에 최소 2개 준비합니다.
4. 두 private subnet으로 RDS DB subnet group을 생성합니다.
5. RDS에는 public IPv4 주소를 부여하지 않습니다.

과제 환경에서 구조를 단순화하려면 기본 VPC를 사용할 수 있지만, RDS의 `Public access`는 반드시 `No`로 설정하고 보안 그룹으로 EC2에서 오는 연결만 허용합니다.

### 2. 보안 그룹

EC2와 RDS에 서로 다른 보안 그룹을 사용합니다.

|보안 그룹|인바운드 규칙|소스|
|---|---|---|
|`tiny-market-ec2-sg`|TCP 80, 443|`0.0.0.0/0`, `::/0`|
|`tiny-market-ec2-sg`|TCP 22|관리자 고정 IP만 허용하거나 규칙을 없애고 Session Manager 사용|
|`tiny-market-rds-sg`|TCP 5432|`tiny-market-ec2-sg` 보안 그룹|
|`tiny-market-redis-sg`(선택)|TCP 6379|`tiny-market-ec2-sg` 보안 그룹|

RDS 5432 포트에 `0.0.0.0/0`을 지정하지 않습니다. EC2 인스턴스에는 가능하면 퍼블릭 SSH 대신 AWS Systems Manager Session Manager를 사용합니다.

ElastiCache를 추가할 경우 Redis를 퍼블릭에 노출하지 않고 private subnet에 배치하며, 6379 포트는 EC2 보안 그룹에서 오는 연결만 허용합니다.

### 3. RDS PostgreSQL 생성

1. Amazon RDS에서 PostgreSQL 데이터베이스를 생성합니다.
2. 개발·과제 환경은 Single-AZ의 작은 burstable 인스턴스로 시작합니다.
3. 실제 운영 환경은 Multi-AZ를 사용합니다.
4. DB 이름은 `tiny_market`으로 설정합니다.
5. `Public access`는 `No`로 설정합니다.
6. 앞에서 생성한 DB subnet group과 `tiny-market-rds-sg`를 연결합니다.
7. 저장 데이터 암호화, 자동 백업, 삭제 방지 기능을 활성화합니다.
8. 자동 백업 보존 기간은 최소 7일로 설정합니다.
9. 마스터 비밀번호는 AWS Secrets Manager에서 관리하거나 안전한 비밀 저장소에 보관합니다.

애플리케이션에는 RDS 마스터 계정을 직접 사용하지 말고 필요한 데이터베이스에만 권한을 가진 별도 계정을 사용합니다. PostgreSQL에 마스터 계정으로 접속한 뒤 다음과 같이 생성할 수 있습니다. 비밀번호는 예시 값을 사용하지 말고 별도로 생성합니다.

```sql
CREATE USER tiny_market_app WITH PASSWORD '충분히-긴-임의의-비밀번호';
GRANT CONNECT ON DATABASE tiny_market TO tiny_market_app;
\c tiny_market
GRANT USAGE, CREATE ON SCHEMA public TO tiny_market_app;
```

마이그레이션을 애플리케이션 계정으로 실행하므로 해당 계정에는 `public` 스키마의 테이블 생성 권한이 필요합니다. 운영 체계가 성숙하면 마이그레이션 전용 계정과 런타임 계정을 분리할 수 있습니다.

### 4. S3 버킷 생성

상품 사진은 운영 환경에서 비공개 S3 버킷에 저장합니다. 다음과 같이 버킷을 준비합니다.

1. `ap-northeast-2` 리전에 고유한 이름의 버킷을 생성합니다.
2. 계정 및 버킷 수준의 **Block all public access** 네 항목을 모두 활성화합니다.
3. 객체 소유권은 `Bucket owner enforced`로 설정하고 ACL을 사용하지 않습니다.
4. 기본 암호화는 SSE-S3 또는 필요 시 SSE-KMS를 사용합니다.
5. 오래된 미완료 멀티파트 업로드를 제거하는 Lifecycle 규칙을 설정합니다.
6. 버킷을 정적 웹사이트로 공개하지 않습니다.

현재 구현은 EC2의 Django 서버가 검증·재인코딩한 이미지를 S3에 업로드하고, 조회할 때 5분 동안 유효한 서명 URL을 생성합니다. 브라우저가 S3에 직접 업로드하지 않으므로 S3 CORS 설정은 필요하지 않습니다. 사용자가 전달한 파일명은 객체 키에 사용하지 않으며 `product-images/<사용자 UUID>/<무작위 UUID>.<확장자>` 형식으로 서버가 생성합니다.

### 5. EC2 IAM 역할

EC2에 장기 AWS Access Key를 저장하지 않습니다. EC2용 IAM Role을 만들고 인스턴스 프로파일로 연결합니다. 다음과 같이 상품 이미지 경로에만 최소 권한을 부여합니다.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListProductImages",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::YOUR_PRIVATE_BUCKET",
      "Condition": {
        "StringLike": {"s3:prefix": ["product-images/*"]}
      }
    },
    {
      "Sid": "ManageProductImages",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_PRIVATE_BUCKET/product-images/*"
    }
  ]
}
```

`YOUR_PRIVATE_BUCKET`을 실제 버킷 이름으로 교체합니다. 버킷 정책에서 전체 공개 권한을 추가하지 않습니다.

### 6. EC2 생성 및 기본 설치

Ubuntu LTS EC2를 생성하고 암호화된 EBS gp3 볼륨을 사용합니다. 인스턴스에 앞에서 만든 EC2 보안 그룹과 IAM Role을 연결합니다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-dev libpq-dev nginx git curl
sudo useradd --system --create-home --home-dir /opt/tiny-market --shell /usr/sbin/nologin tiny-market
sudo mkdir -p /opt/tiny-market /etc/tiny-market
sudo chown -R tiny-market:www-data /opt/tiny-market
```

저장소 코드를 `/opt/tiny-market`에 배치한 뒤 애플리케이션 사용자의 권한으로 가상환경을 구성합니다.

```bash
sudo -u tiny-market python3 -m venv /opt/tiny-market/.venv
sudo -u tiny-market /opt/tiny-market/.venv/bin/python -m pip install -r /opt/tiny-market/requirements.txt
```

### 7. RDS 인증서 설치

RDS 서버 인증서까지 검증하려면 AWS가 제공하는 CA 번들을 저장합니다.

```bash
sudo mkdir -p /etc/tiny-market/certs
sudo curl -o /etc/tiny-market/certs/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
sudo chmod 644 /etc/tiny-market/certs/global-bundle.pem
```

이후 `DB_SSLMODE=verify-full`과 인증서 경로를 환경변수에 설정합니다.

### 8. 운영 환경변수 설정

`/etc/tiny-market/tiny-market.env` 파일을 생성하고 권한을 제한합니다.

```dotenv
DJANGO_DEBUG=false
DJANGO_SECRET_KEY=충분히-긴-무작위-비밀키
DJANGO_ALLOWED_HOSTS=market.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://market.example.com
DJANGO_TRUSTED_PROXY_IPS=127.0.0.1,::1

DB_HOST=RDS-ENDPOINT.ap-northeast-2.rds.amazonaws.com
DB_PORT=5432
DB_NAME=tiny_market
DB_USER=tiny_market_app
DB_PASSWORD=별도로-생성한-DB-비밀번호
DB_SSLMODE=verify-full
DB_SSLROOTCERT=/etc/tiny-market/certs/global-bundle.pem

DJANGO_SECURE_SSL_REDIRECT=true
DJANGO_SESSION_COOKIE_SECURE=true
DJANGO_CSRF_COOKIE_SECURE=true

AWS_STORAGE_BUCKET_NAME=YOUR_PRIVATE_BUCKET
AWS_S3_REGION_NAME=ap-northeast-2

# ElastiCache를 사용할 때 rediss:// TLS 엔드포인트를 설정합니다.
REDIS_URL=rediss://ELASTICACHE-ENDPOINT:6379/0

REPORT_BLOCK_THRESHOLD=3
REPORT_RATE_LIMIT_PER_HOUR=10
TRANSFER_RATE_LIMIT_PER_MINUTE=5
SEARCH_RATE_LIMIT_PER_MINUTE=60
ADMIN_REAUTH_MAX_AGE_SECONDS=300
```

비밀키는 다음과 같이 생성할 수 있습니다.

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(64))'
```

환경 파일의 소유권과 권한을 제한합니다.

```bash
sudo chown root:tiny-market /etc/tiny-market/tiny-market.env
sudo chmod 640 /etc/tiny-market/tiny-market.env
```

이 파일과 실제 비밀번호를 Git에 커밋하지 않습니다. 장기적으로는 DB 비밀번호와 Django 비밀키를 AWS Secrets Manager 또는 SSM Parameter Store에서 주입하도록 변경하는 것이 좋습니다.

### 9. 데이터베이스와 정적 파일 준비

```bash
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py migrate'
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py collectstatic --noinput'
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py check --deploy'
```

최초 관리자 계정은 다음 명령으로 생성하되 강력한 고유 비밀번호를 사용합니다.

```bash
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py createsuperuser'
```

### 10. Daphne ASGI systemd 서비스

저장소의 `deploy/tiny-market.service.example`을 복사합니다.

```bash
sudo cp /opt/tiny-market/deploy/tiny-market.service.example /etc/systemd/system/tiny-market.service
sudo systemctl daemon-reload
sudo systemctl enable --now tiny-market
sudo systemctl status tiny-market
```

서비스는 전용 `tiny-market` 사용자로 실행되며 `/run/tiny-market/daphne.sock` 유닉스 소켓을 통해 Nginx와 통신합니다. Daphne는 일반 HTTP 요청과 WebSocket 요청을 함께 처리합니다.

### 11. Nginx와 HTTPS

`deploy/nginx.conf.example`의 `market.example.com`을 실제 도메인으로 바꿔 설치합니다. 예제에는 WebSocket의 `Upgrade`와 `Connection` 헤더 전달 설정이 포함되어 있습니다.

```bash
sudo cp /opt/tiny-market/deploy/nginx.conf.example /etc/nginx/sites-available/tiny-market
sudo ln -s /etc/nginx/sites-available/tiny-market /etc/nginx/sites-enabled/tiny-market
sudo nginx -t
sudo systemctl reload nginx
```

도메인의 DNS A 레코드를 EC2 Elastic IP로 연결하고 Let's Encrypt Certbot 또는 Application Load Balancer와 ACM을 이용해 HTTPS를 적용합니다. HTTPS 구성이 완료되기 전에는 `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE`를 활성화하면 정상 로그인할 수 없으므로, 인증서 적용과 동시에 세 값을 `true`로 전환합니다.

Nginx를 같은 EC2에서 사용할 때 Django는 로컬 프록시가 덮어쓴 `X-Real-IP`만 신뢰합니다. 외부 요청의 임의 헤더는 신뢰하지 않도록 구현되어 있습니다. 프록시 구조를 변경하면 `DJANGO_TRUSTED_PROXY_IPS`도 실제 신뢰 가능한 프록시 주소만 포함하도록 수정해야 합니다.

운영 환경의 채팅은 HTTPS와 함께 `wss://`로 연결됩니다. 인증 쿠키가 포함되는 WebSocket 요청은 Django `ALLOWED_HOSTS`를 기준으로 Origin을 검사하므로 실제 서비스 도메인을 정확히 설정해야 합니다.

### 선택 사항: ElastiCache Redis

`REDIS_URL`을 비워 두면 단일 Daphne 프로세스에서 사용할 수 있는 인메모리 채널과 캐시를 사용합니다. 과제 로컬 실행과 단일 프로세스 확인에는 충분하지만, 여러 ASGI 프로세스나 여러 EC2에서는 채팅 이벤트와 Rate Limiting 상태를 공유하지 못합니다.

확장 또는 실제 운영 환경에서는 private ElastiCache Redis를 만들고 전송 중 암호화를 활성화한 뒤 `REDIS_URL=rediss://...`를 설정합니다. Redis에는 채팅 원문을 영구 저장하지 않으며, 채팅 기록의 원본은 RDS PostgreSQL에 저장됩니다.

### 12. 배포 확인

1. `https://도메인/healthz/`가 `{"status":"ok"}`를 반환하는지 확인합니다.
2. 회원가입 후 데이터가 RDS의 `accounts_user` 테이블에 저장되는지 확인합니다.
3. 데이터베이스의 `password` 열이 원문이 아니라 `argon2$...` 형식인지 확인합니다.
4. HTTP 요청이 HTTPS로 전환되는지 확인합니다.
5. 응답 쿠키에 `Secure`, `HttpOnly`, `SameSite=Lax`가 적용되는지 확인합니다.
6. `/admin/`이 404를 반환하고, 일반 사용자가 `/manage/`에 직접 접근하면 403을 반환하는지 확인합니다.
7. EC2에서만 RDS 5432 포트에 연결할 수 있는지 확인합니다.
8. S3 버킷의 퍼블릭 접근 차단이 유지되는지 확인합니다.
9. JPEG·PNG·WebP 상품 사진이 등록되고 S3 객체 키가 `product-images/` 아래에 생성되는지 확인합니다.
10. 다른 사용자가 상품 수정·삭제 URL을 직접 요청했을 때 404 응답을 받는지 확인합니다.
11. `wss://도메인/ws/chat/global/` 연결이 로그인 사용자에게만 허용되는지 확인합니다.
12. 두 사용자의 1대1 채팅을 제3자가 연결했을 때 거부되는지 확인합니다.
13. 채팅 메시지가 RDS에 저장되고 새로고침 후에도 표시되는지 확인합니다.
14. 동일 사용자가 10초 안에 10개를 넘는 메시지를 보내면 제한되는지 확인합니다.
15. 서로 다른 3명이 같은 상품을 신고하면 상품이 목록과 상세에서 차단되는지 확인합니다.
16. 서로 다른 3명이 같은 사용자를 신고하면 계정이 비활성화되고 해당 사용자의 상품이 숨겨지는지 확인합니다.

## 운영 및 업데이트

코드를 업데이트할 때는 데이터베이스 스냅샷 또는 자동 백업 상태를 확인한 후 다음 순서로 진행합니다.

```bash
sudo -u tiny-market /opt/tiny-market/.venv/bin/python -m pip install -r /opt/tiny-market/requirements.txt
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py migrate'
sudo -u tiny-market bash -c 'set -a; source /etc/tiny-market/tiny-market.env; set +a; /opt/tiny-market/.venv/bin/python /opt/tiny-market/manage.py collectstatic --noinput'
sudo systemctl restart tiny-market
```

정기적으로 RDS 복구 테스트, 로그인 및 채팅 제한 로그, EC2·RDS·Redis 보안 업데이트, Django/Channels 보안 패치, S3 접근 정책을 점검합니다.

## 보안 구현 요약

- Argon2 비밀번호 해시와 Django 비밀번호 강도 검증
- 아이디 및 이메일의 대소문자 무관 중복 방지
- 모든 상태 변경 폼의 CSRF 보호
- 로그인 실패 5회 시 아이디와 IP 조합을 15분 동안 제한
- 세션 쿠키 `HttpOnly`, `SameSite=Lax`, 운영 환경 `Secure`
- 30분 유휴 세션 만료 및 브라우저 종료 시 세션 만료
- 자기소개 길이 제한과 Django 템플릿 자동 출력 인코딩
- 공개 프로필에서 이메일 및 인증정보 제외
- 운영 환경 HTTPS 강제, HSTS, 클릭재킹 및 MIME 스니핑 방어 헤더
- ORM 사용과 데이터베이스 고유 제약조건 적용
- 운영 오류 화면에서 내부 스택 트레이스 비공개
- 상품명·설명·가격의 서버 측 길이 및 범위 검증
- 이미지 5MB 제한, 실제 이미지 형식 검사, 최대 2048px 재인코딩과 메타데이터 제거
- 상품 소유자만 수정·삭제할 수 있는 객체 단위 접근 제어
- 삭제 상품의 소프트 삭제와 S3 이미지 제거
- 비공개 S3 버킷과 5분 만료 서명 URL 사용
- 인증된 세션만 WebSocket 연결 허용
- `AllowedHostsOriginValidator`를 통한 교차 사이트 WebSocket 요청 차단
- 1대1 채팅 참여자 서버 측 검증과 메시지 1~1000자 제한
- 사용자별 10초당 채팅 메시지 10개 제한
- 채팅 메시지 RDS 영구 저장 및 화면 출력 인코딩
- 신고 사유 10~1000자 검증과 CSRF 보호
- 자기 신고·자기 상품 신고 및 동일 대상 중복 신고 차단
- 사용자별 시간당 신고 횟수 제한
- 서로 다른 3명의 신고 누적 시 상품 차단 또는 사용자 휴면 전환
- 자동 조치 내용을 수정할 수 없는 감사 이벤트로 기록

## 참고 문서

- [Django 5.2 인증 시스템](https://docs.djangoproject.com/en/5.2/topics/auth/default/)
- [Django 배포 체크리스트](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
- [Amazon RDS 암호화](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Overview.Encryption.html)
- [Amazon RDS 자동 백업](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html)
- [Amazon S3 퍼블릭 접근 차단](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)
- [Amazon S3 Presigned URL](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)
- [Django Channels WebSocket 보안](https://channels.readthedocs.io/en/stable/topics/security.html)
- [Amazon ElastiCache 문서](https://docs.aws.amazon.com/elasticache/)
