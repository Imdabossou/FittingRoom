package uk.jimtec.fittingroom

import org.junit.Assert.assertEquals
import org.junit.Test
import uk.jimtec.fittingroom.data.normaliseAddress

class AddressTest {
    @Test fun addsSchemeAndDefaultPort() = assertEquals("https://192.168.1.20:8720", normaliseAddress("192.168.1.20"))
    @Test fun keepsAGivenPort() = assertEquals("https://192.168.1.20:9000", normaliseAddress(" 192.168.1.20:9000/ "))
    @Test fun upgradesPlainHttp() = assertEquals("https://box.local:8720", normaliseAddress("http://box.local"))
    @Test fun leavesHttpsAlone() = assertEquals("https://box.local:8720", normaliseAddress("https://box.local:8720"))
    @Test fun ignoresCapitalsInTheScheme() = assertEquals("https://box.local:8720", normaliseAddress("Https://box.local"))
    @Test fun ipv6GetsAPort() = assertEquals("https://[fd00::2]:8720", normaliseAddress("[fd00::2]"))
}
