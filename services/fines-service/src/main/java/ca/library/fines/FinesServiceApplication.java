package ca.library.fines;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class FinesServiceApplication {
    public static void main(String[] args) {
        SpringApplication.run(FinesServiceApplication.class, args);
    }
}
