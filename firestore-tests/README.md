# Test Firestore Rules

Kiểm tra `../firestore.rules` trên Firestore emulator, dùng project giả `demo-meowcoffee`, không đụng dữ liệu thật.

## Cần có

- Firebase CLI (`firebase --version`)
- Java 11 trở lên. Máy đã cài Android Studio thì dùng luôn JDK đi kèm: `C:\Program Files\Android\Android Studio\jbr`
- Cài thư viện một lần: `npm install` trong thư mục này

## Chạy (từ thư mục gốc dự án, PowerShell)

```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"; $env:Path = "$env:JAVA_HOME\bin;$env:Path"
firebase emulators:exec --only firestore --project demo-meowcoffee "npm --prefix firestore-tests test"
```

## Nội dung

- `helpers.js`: tạo môi trường test, các tài khoản mẫu (admin, nhân viên, khách, shipper, tài khoản bị khóa) và đơn hàng mẫu.
- `rules.test.js`: các nhóm test theo collection: users, products, settings, counters, đơn tại quầy, đơn online, `shipper_status`, đối soát COD, `order_tracking`, chat, giỏ hàng, sổ địa chỉ, giao dịch ngân hàng.

Mỗi lần sửa `firestore.rules`, chạy lại bộ test này trước khi deploy.
