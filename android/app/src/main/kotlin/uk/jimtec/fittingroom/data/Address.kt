package uk.jimtec.fittingroom.data

/** What a person types into "Server address", made into https://host:port. */
fun normaliseAddress(address: String, defaultPort: Int = 8720): String {
    var a = address.trim().trimEnd('/')
    if (a.startsWith("http://")) a = "https://" + a.removePrefix("http://")
    if (!a.startsWith("https://")) a = "https://$a"
    if (Regex("^https://[^/:]+$").matches(a) || Regex("^https://\\[[^]]+]$").matches(a)) a += ":$defaultPort"
    return a
}
